"""Launch the two services for local development or an isolated end-to-end check."""

from pathlib import Path
import os, sys, subprocess, time, tempfile, shutil
from contextlib import ExitStack

import httpx

root = Path(__file__).resolve().parents[1]
browser = "--browser" in sys.argv
check = "--test" in sys.argv or browser
ports = (18101, 18080) if check else (8101, 8765)


def shutdown(p):
    if p.poll() is None:
        p.terminate()
        p.wait(timeout=15)


if __name__ == "__main__":
    with ExitStack() as ctx:
        env = {
            **os.environ,
            "MODEL_URL": f"http://127.0.0.1:{ports[0]}",
            "QH_URL": f"http://127.0.0.1:{ports[1]}",
        }
        if check:
            tmp = ctx.enter_context(tempfile.TemporaryDirectory())
            env["QH_DB"] = str(Path(tmp) / "demo.db")
        for name, port, url in zip(
            ["model-service.app:app", "backend.app:create_app"],
            ports,
            ["MODEL_URL", "QH_URL"],
        ):
            cmd = [
                sys.executable,
                "-m",
                "uvicorn",
                name,
                "--host",
                "127.0.0.1",
                "--port",
                str(port),
            ]
            if url == "QH_URL":
                cmd.append("--factory")
            if check:
                cmd += ["--log-level", "warning"]
            p = subprocess.Popen(cmd, env=env, cwd=root)
            ctx.callback(shutdown, p)
            for _ in range(150):
                if p.poll() is not None:
                    raise RuntimeError("服务退出，请检查端口和依赖")
                try:
                    if httpx.get(
                        env[url] + "/health", trust_env=False, timeout=0.5
                    ).is_success:
                        break
                except httpx.HTTPError:
                    pass
                time.sleep(0.2)
            else:
                raise TimeoutError(name)
        if check:
            subprocess.run(
                [sys.executable, "scripts/smoke.py"], env=env, cwd=root, check=True
            )
            if browser:
                npm = shutil.which("npm.cmd" if os.name == "nt" else "npm")
                if not npm:
                    raise RuntimeError("浏览器验证需要 Node.js 和 npm")
                subprocess.run(
                    [npm, "--prefix", "frontend", "run", "smoke"],
                    env=env, cwd=root, check=True
                )
        else:
            print(env["QH_URL"] + "/docs")
            try:
                p.wait()
            except KeyboardInterrupt:
                pass
