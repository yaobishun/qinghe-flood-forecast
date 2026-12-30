<script setup lang="ts">
import {
  defineAsyncComponent,
  computed,
  ref,
  onMounted,
  onUnmounted,
  shallowRef,
} from "vue";
import {
  Activity,
  ArrowRight,
  ArrowLeft,
  ArrowUpRight,
  Bell,
  ChevronRight,
  ClipboardCheck,
  CloudRain,
  Database,
  Download,
  FileCheck2,
  Gauge,
  History,
  Layers3,
  LogOut,
  Menu,
  Play,
  Plus,
  Radio,
  RefreshCw,
  ScanLine,
  ShieldCheck,
  Timer,
  Trash2,
  Upload,
  UserRound,
  Waves,
  X,
} from "lucide-vue-next";
import { ElMessage } from "element-plus";
const Hydrograph = defineAsyncComponent(() => import("./Hydrograph.vue"));
function toast(
  message: string,
  type: "success" | "error" | "info" | "warning" = "success",
) {
  ElMessage.closeAll();
  ElMessage({
    message,
    type,
    duration: type === "error" ? 4200 : 1600,
    showClose: true,
  });
}
type Row = Record<string, any>;
const pages = [
  "预报工作台",
  "水文数据",
  "预报记录",
  "方案管理",
  "复核签发",
  "值班日志",
];
const icons = [Gauge, Database, History, Layers3, ClipboardCheck, Activity];
const roles: Record<string, string> = {
  forecaster: "预报员",
  chief: "值班长",
  admin: "管理员",
};
const page = ref(0),
  drawer = ref(false),
  busy = ref(false),
  modal = ref(""),
  logged = ref(false);
const token = ref(sessionStorage.getItem("token") || ""),
  role = ref(sessionStorage.getItem("role") || "forecaster"),
  password = ref("");
const datasets = ref<Row[]>([]),
  schemes = ref<Row[]>([]),
  jobs = ref<Row[]>([]),
  alerts = ref<Row[]>([]),
  logs = ref<Row[]>([]);
const overview = ref<Row>({}),
  monitor = ref<Row>({}),
  batch = shallowRef<Row>(),
  entry = shallowRef<Row>(),
  compare = shallowRef<Row>();
const dataset = ref(""),
  sid = ref(1),
  mode = ref("plain"),
  cut = ref(8),
  query = ref(""),
  filter = ref("all");
const name = ref(""),
  raw = ref(""),
  state = ref(""),
  draft = ref<Row>({}),
  editing = ref<number>(),
  comment = ref("");
const current = computed(
  () =>
    schemes.value.find((s) => s.id === sid.value)?.current ||
    overview.value.active,
);
const input = computed(
  () => entry.value?.snapshot?.input || batch.value?.series,
);
const result = computed(() => entry.value?.result);
const limits = computed(
  () => entry.value?.snapshot?.thresholds || overview.value.thresholds || [],
);
const knownCount = computed(() => input.value?.obs?.filter((q: unknown) => q != null).length ?? 0);
const maxCut = computed(() => Math.min(knownCount.value, (input.value?.time?.length || 1) - 1));
const partial = computed(() => knownCount.value > 0 && knownCount.value < input.value.time.length);
const peaks = computed(
  () =>
    result.value?.peak ??
    (input.value?.obs ? Math.max(...input.value.obs.slice(0, knownCount.value)) : null),
);
const total = computed(() =>
  input.value?.rain?.reduce((a: number, b: number) => a + b, 0),
);
const peakAt = computed(
  () =>
    result.value?.peak_time ||
    input.value?.time?.[input.value?.obs?.indexOf(peaks.value)] ||
    "—",
);
const level = computed(() =>
  peaks.value == null
    ? "待计算"
    : peaks.value >= limits.value[1]
      ? "达到保证"
      : peaks.value >= limits.value[0]
        ? "达到警戒"
        : "警戒以下",
);
const metrics = computed(() => result.value?.metrics);
const candidates = computed(() =>
  datasets.value.filter((d) => !d.issues.length),
);
const statuses: Record<string, string> = {
  failed: "失败",
  queued: "排队中",
  running: "计算中",
  done: "待复核",
};
const records = computed(() =>
  jobs.value.filter(
    (j) =>
      (page.value !== 4 || (j.status === "done" && j.purpose !== "replay")) &&
      (!query.value ||
        [j.name, j.id, j.scheme_name].join(" ").includes(query.value)) &&
      (filter.value === "all" ||
        (filter.value === "issued"
          ? j.issued
          : !j.issued && filter.value === j.status && (j.status !== "done" || j.purpose !== "replay"))),
  ),
);
const fmt = (v: any, n = 2) => (v == null ? "—" : Number(v).toFixed(n));
const stamp = (s?: string) => s?.slice(0, 19).replace("T", " ") || "—";
const eventName = (d: Row) =>
  d.name + (d.id.startsWith("event") ? "  /  " + d.id : "");
const modelUp = computed(() => monitor.value.model?.status === "ok");
let refreshing = false,
  timer = 0;
async function request(
  path: string,
  body?: any,
  method?: string,
  binary = false,
) {
  const headers: Record<string, string> = {
    "Content-Type": "application/json",
  };
  if (token.value) headers.Authorization = "Bearer " + token.value;
  if (body !== undefined || method === "DELETE")
    headers["Idempotency-Key"] = crypto.randomUUID();
  const response = await fetch("/api/v1/" + path, {
    method: method || (body === undefined ? "GET" : "POST"),
    headers,
    body: body === undefined ? undefined : JSON.stringify(body),
  });
  if (!response.ok) {
    const e = await response.json().catch(() => ({}));
    if (response.status === 401) clear();
    const detail = Array.isArray(e.detail)
      ? e.detail.map((x: any) => x.loc.at(-1) + " " + x.msg).join("，")
      : e.detail;
    throw Object.assign(new Error(detail || "服务暂不可用"), {status: response.status});
  }
  return binary ? response.blob() : response.json();
}
async function act(fn: () => Promise<any>) {
  if (busy.value) return;
  busy.value = true;
  try {
    await fn();
  } catch (e: any) {
    toast(e.message, "error");
  } finally {
    busy.value = false;
  }
}
function clear() {
  ElMessage.closeAll();
  logged.value = false;
  token.value = "";
  password.value = "";
  sessionStorage.removeItem("token");
  entry.value = undefined;
  batch.value = undefined;
  compare.value = undefined;
  modal.value = "";
  drawer.value = false;
  alerts.value = [];
  page.value = 0;
  mode.value = "plain";
  filter.value = "all";
  query.value = "";
}
async function logout() {
  try {
    await request("logout", {});
  } finally {
    clear();
  }
}
async function login() {
  const info = await request("login", {
    username: role.value,
    password: password.value,
  });
  token.value = info.token;
  sessionStorage.setItem("token", info.token);
  sessionStorage.setItem("role", role.value);
  password.value = "";
  await start();
}
async function refresh() {
  const rows = await Promise.all(
    [
      "overview",
      "datasets",
      "schemes",
      "forecasts",
      "alerts",
      "monitor",
      "audits",
    ].map((p) => request(p)),
  );
  [
    overview.value,
    datasets.value,
    schemes.value,
    jobs.value,
    alerts.value,
    monitor.value,
    logs.value,
  ] = rows;
}
async function start() {
  await refresh();
  sid.value = overview.value.active.scheme;
  await choose(overview.value.active.dataset);
  logged.value = true;
}
async function tick() {
  if (!logged.value || busy.value || refreshing) return;
  refreshing = true;
  try {
    const a = await request("alerts");
    if (a[0] && a[0].id !== alerts.value[0]?.id) {
      toast(a[0].message, "info");
      if ("Notification" in window && Notification.permission === "granted")
        new Notification("青河值班消息", { body: a[0].message });
    }
    alerts.value = a;
    const [m, j] = await Promise.all([
      request("monitor"),
      request("forecasts"),
    ]);
    monitor.value = m;
    jobs.value = j;
    if (page.value === 5) logs.value = await request("audits");
  } catch {
    monitor.value = { ...monitor.value, model: { status: "offline" } };
  } finally {
    refreshing = false;
  }
}
onMounted(() => {
  if (token.value) act(start);
  timer = window.setInterval(tick, 10000);
});
onUnmounted(() => clearInterval(timer));
function go(i: number) {
  page.value = i;
  modal.value = "";
  drawer.value = false;
  query.value = "";
  filter.value = "all";
}
async function choose(id: string) {
  const b = await request("datasets/" + id);
  dataset.value = id;
  batch.value = b;
  const count = b.series.obs?.filter((v: unknown) => v != null).length ?? 0;
  cut.value = Math.max(1, Math.min(count, b.n - 1, count < b.n ? count : 8));
  entry.value = undefined;
  compare.value = undefined;
  mode.value = "plain";
}
async function switchScheme() {
  await choose(current.value.dataset);
}
async function show(id: string) {
  const d = await request("forecasts/" + id);
  if (d.status !== "done") {
    entry.value = d;
    modal.value = "任务详情";
    return;
  }
  if (!datasets.value.some((x) => x.id === d.dataset)) await refresh();
  await choose(d.dataset);
  entry.value = d;
  compare.value = undefined;
  sid.value = schemes.value.some((s) => s.id === d.scheme)
    ? d.scheme
    : overview.value.active.scheme;
  go(0);
}
async function compute(id?: string) {
  let res: Row;
  try {
    res = await request(
    id ? "forecasts/" + id + "/replay" : "forecasts",
    id
      ? {}
      : {
          scheme: sid.value,
          version: current.value.version,
          require_active: sid.value === overview.value.active.scheme,
          dataset: dataset.value,
          ensemble: mode.value === "ensemble",
          correct_until: mode.value === "correct" ? cut.value : 0,
        },
  );
  } catch (e: any) {
    if (id || e.status !== 409) throw e;
    const previous = current.value;
    const wasActive = sid.value === overview.value.active.scheme;
    await refresh();
    if (wasActive || !schemes.value.some(s => s.id === sid.value)) sid.value = overview.value.active.scheme;
    draft.value = { before: previous, message: e.message };
    modal.value = "方案已变更";
    return;
  }
  modal.value = "";
  for (let n = 0; n < 360; n++) {
    const d = await request("forecasts/" + res.id);
    if (d.status === "failed") {
      await refresh();
      throw new Error(d.error);
    }
    if (d.status === "done") {
      await refresh();
      await show(d.id);
      toast(id ? "快照复算完成" : "预报已完成");
      return;
    }
    await new Promise((r) => setTimeout(r, 500));
  }
  throw new Error("计算仍在继续，请稍后在预报记录查看");
}
async function issue() {
  await request("forecasts/" + entry.value!.id + "/issue", {
    comment: comment.value,
  });
  modal.value = "";
  await refresh();
  await show(entry.value!.id);
  toast("已签发，产品可下载");
}
async function download(kind: string) {
  const id = entry.value!.id;
  const file = await request(
    "forecasts/" + id + "/" + kind,
    undefined,
    "GET",
    true,
  );
  save(file, id.slice(0, 8) + "-" + kind + (kind === "product" ? ".json" : ""));
}
function saveCsv() {
  save(
    new Blob(["\uFEFF" + draft.value.raw], { type: "text/csv" }),
    "qinghe.csv",
  );
}
function save(blob: Blob, name: string) {
  const a = document.createElement("a");
  a.href = URL.createObjectURL(blob);
  a.download = name;
  a.click();
  setTimeout(() => URL.revokeObjectURL(a.href), 5000);
}
async function editData(id?: string) {
  const d = await request("datasets/" + (id || "example"));
  name.value = id ? d.name + " · 订正" : "新预报批次";
  state.value = JSON.stringify(d.state, null, 2);
  raw.value = d.raw;
  modal.value = "导入水文数据";
}
async function upload() {
  const saved = await request("datasets", {
    csv: raw.value,
    state: JSON.parse(state.value),
    name: name.value,
  });
  await refresh();
  modal.value = "";
  if (saved.issues.length) {
    toast("存在异常，批次已隔离", "warning");
    await inspect(saved.id);
  } else toast("数据已入库");
}
async function inspect(id: string) {
  draft.value = await request("datasets/" + id);
  modal.value = "批次详情";
}
function editScheme(s?: Row) {
  editing.value = s?.id;
  draft.value = JSON.parse(
    JSON.stringify((s || schemes.value[0]).versions[0].config),
  );
  if (!s) draft.value.name = "新预报方案";
  draft.value.note = "";
  modal.value = s ? "新建版本" : "新增方案";
}
async function writeScheme() {
  await request(
    editing.value ? "schemes/" + editing.value + "/versions" : "schemes",
    draft.value,
  );
  await refresh();
  modal.value = "";
  toast("四场回归通过，已保存。可在版本列表中启用");
}
async function change(s: Row, v?: number) {
  if (
    !confirm(
      v
        ? "确认启用 " + s.current.name + " 的 v" + v + " 版本？"
        : "确认归档该方案？历史快照将继续保留。",
    )
  )
    return;
  if (v) await request("schemes/" + s.id + "/activate/" + v, {});
  else await request("schemes/" + s.id, undefined, "DELETE");
  await refresh();
  sid.value = overview.value.active.scheme;
  await switchScheme();
  toast("方案已更新");
}
async function compareRun(id: string) {
  compare.value = id ? (await request("forecasts/" + id)).result : undefined;
}
async function notify() {
  if (!("Notification" in window)) throw new Error("当前浏览器不支持桌面通知");
  const status = await Notification.requestPermission();
  ElMessage.info(
    status === "granted" ? "页面打开时将接收桌面通知" : "仍可在站内查看通知",
  );
}
</script>
<template>
  <div v-if="!logged" class="login">
    <div class="hero">
      <div class="brand">
        <i><Waves /></i>青河流域
      </div>
      <div>
        <p class="en">QINGHE &nbsp; / &nbsp; FLOOD FORECASTING</p>
        <h1>青河流域<br />洪水预报系统</h1>
        <p>新安江模型　 ·　 六站雨情　 ·　 流域洪水演算</p>
      </div>
      <div class="river">
        <svg viewBox="0 0 800 420" preserveAspectRatio="none">
          <path
            v-for="n in 48"
            :key="n"
            :d="
              'M-70 ' +
              (190 + n * 6) +
              ' Q120 ' +
              (270 + n * 5) +
              ' 325 ' +
              (180 + n * 3) +
              ' T 615 ' +
              (145 + n * 3) +
              ' T 890 ' +
              (45 + n * 7)
            "
            fill="none"
            stroke="currentColor"
            stroke-width="1.1"
          />
        </svg>
      </div>
      <span class="footnote">青河水文站　/　虚拟教学流域</span>
    </div>
    <form class="signin" @submit.prevent="act(login)">
      <div class="loginIcon"><Waves /></div>
      <h2>登录工作台</h2>
      <p>请选择本次值班身份</p>
      <div class="tabs">
        <button
          v-for="(r, key) in roles"
          type="button"
          :class="{ on: role === key }"
          @click="role = key"
          :key="key"
        >
          {{ r }}
        </button>
      </div>
      <label
        >账号<input :value="role" readonly autocomplete="username"
      /></label>
      <label
        >密码<input
          type="password"
          v-model="password"
          placeholder="请输入登录密码"
          autocomplete="current-password"
          required
      /></label>
      <button class="primary big" :disabled="busy">
        {{ busy ? "登录中…" : "登录系统" }} <ArrowRight />
      </button>
      <small>本地演示口令 <b>qinghe-demo</b> · 仅供课程实践</small>
    </form>
  </div>
  <div v-else class="shell">
    <div v-if="drawer" class="veil" @click="drawer = false"></div>
    <aside :class="{ open: drawer }">
      <div class="brand">
        <i><Waves /></i>
        <div>青河流域<small>FLOOD FORECAST</small></div>
      </div>
      <div class="section">业务导航</div>
      <button
        v-for="(p, i) in pages"
        :key="p"
        :class="{ active: page === i }"
        @click="go(i)"
      >
        <component :is="icons[i]" />{{ p
        }}<span
          v-if="i === 4 && jobs.some((j) => j.status === 'done' && !j.issued && j.purpose !== 'replay')"
          class="count"
          >{{
            jobs.filter((j) => j.status === "done" && !j.issued && j.purpose !== "replay").length
          }}</span
        >
      </button>
      <div class="sidebottom">
        <span><Radio /> 模型服务</span
        ><b :class="{ down: !modelUp }"
          ><em></em>{{ modelUp ? "在线" : "离线" }}</b
        ><small>{{ overview.model }}　·　教学环境</small>
      </div>
    </aside>
    <main>
      <header>
        <button class="ghost phone" @click="drawer = true"><Menu /></button>
        <div class="crumb">
          洪水预报系统 <ChevronRight /> <strong>{{ pages[page] }}</strong>
        </div>
        <div class="spacer"></div>
        <button class="ghost" title="刷新" @click="act(refresh)">
          <RefreshCw />
        </button>
        <button class="ghost dot" title="值班消息" @click="modal = '值班消息'">
          <Bell /><i v-if="alerts.length" />
        </button>
        <span class="avatar"><UserRound /></span><b>{{ roles[role] }}</b
        ><button class="ghost" title="退出登录" @click="act(logout)">
          <LogOut />
        </button>
      </header>
      <div class="workspace">
        <div class="title">
          <div>
            <h2>{{ pages[page] }}</h2>
            <p>
              青河水文站　·　流域面积 {{ overview.area }} km²　·　{{
                overview.dt
              }}
              h 时段
            </p>
          </div>
          <div class="actions" v-if="page === 0">
            <button v-if="entry" @click="act(() => choose(dataset))">
              <ArrowLeft />返回起报
            </button>
            <button v-else @click="go(2)"><History />历史记录</button>
            <button
              class="primary"
              v-if="role !== 'admin' && !entry"
              :disabled="busy || !modelUp"
              @click="act(() => compute())"
            >
              <Play />{{ busy ? "处理中…" : "开始预报" }}
            </button>
            <button
              v-if="entry && role !== 'admin'"
              class="primary"
              :disabled="busy || !modelUp"
              @click="act(() => compute(entry?.id))"
            >
              <RefreshCw />快照回放
            </button>
          </div>
          <div class="actions" v-if="page === 1">
            <button
              @click="
                act(async () => {
                  await request('patrol', {});
                  await refresh();
                  toast('巡检完成');
                })
              "
            >
              <ScanLine />立即巡检</button
            ><button
              v-if="role !== 'chief'"
              class="primary"
              @click="act(() => editData())"
            >
              <Upload />导入 CSV
            </button>
          </div>
          <button
            v-if="page === 3 && role === 'admin'"
            class="primary"
            @click="editScheme()"
          >
            <Plus />新增方案
          </button>
          <button v-if="page === 5" @click="act(notify)">
            <Bell />启用桌面通知
          </button>
        </div>
        <div class="note danger" v-if="!modelUp">
          计算服务离线，历史结果仍可查看。服务恢复后可按快照重试。
        </div>
        <template v-if="page === 0 && input">
          <div v-if="!entry" class="panel settings">
            <label
              >水文数据<select
                :value="dataset" :disabled="busy"
                @change="
                  act(() => choose(($event.target as HTMLSelectElement).value))
                "
              >
                <option v-for="d in candidates" :key="d.id" :value="d.id">
                  {{ eventName(d) }}
                </option>
              </select></label
            >
            <label
              >预报方案<select :disabled="busy" v-model="sid" @change="act(switchScheme)">
                <option v-for="s in schemes" :key="s.id" :value="s.id">
                  {{ s.current.name }} · v{{ s.selected }}
                </option>
              </select></label
            >
            <label
              >计算方式<select :disabled="busy" v-model="mode">
                <option value="plain">常规预报</option>
                <option v-if="dataset === 'event2'" value="ensemble">
                  集合预报 · 15 组情景
                </option>
                <option v-if="maxCut > 0" value="correct">滚动校正</option>
              </select></label
            >
            <label v-if="mode === 'correct'"
              >校正至第 N 时段<input
                v-model.number="cut"
                type="number"
                min="1"
                :max="maxCut"
            /></label>
          </div>
          <div v-else class="panel settings review">
            <div>
              <b>{{ entry.snapshot.name }}</b>
              <span class="tag" :class="{ green: entry.issued }">{{
                entry.issued ? "已签发" : entry.purpose === "replay" ? "历史回放" : "待复核"
              }}</span>
              <p>
                {{ entry.snapshot.scheme.name }} v{{ entry.version }}　·　{{
                  entry.snapshot.input.model
                }}　·　{{ stamp(entry.created) }}
              </p>
            </div>
            <div class="actions">
              <button @click="modal = '任务详情'"><Layers3 />快照</button
              ><button @click="act(() => download('errors.csv'))">
                <Download />误差表
              </button>
              <button
                v-if="entry.issued"
                class="primary"
                @click="act(() => download('product'))"
              >
                <FileCheck2 />下载产品
              </button>
              <button
                v-else-if="role === 'chief' && entry.purpose !== 'replay'"
                class="primary"
                @click="
                  comment = '';
                  modal = '复核签发';
                "
              >
                <ShieldCheck />复核签发
              </button>
            </div>
          </div>
          <div v-if="entry?.purpose === 'replay'" class="note">历史回放仅供复盘，不发送洪水预警，也不进入签发流程。</div>
          <div v-if="result?.replay_max_diff != null" class="note">
            按历史快照复算完成，最大流量差
            {{ fmt(result.replay_max_diff, 6) }} m³/s
          </div>
          <div v-if="partial" class="note">前 {{knownCount}} 个时段有实测。自 {{input.time[knownCount]}} 起的 {{input.time.length-knownCount}} 个时段为未来预报期，未观测流量保留为空。</div>
          <div class="note" v-if="!partial && result?.corrections?.length">
            <template v-if="result.forecast_start">预报从 {{ result.forecast_start }} 开始，共 {{ result.forecast_count }} 个时段。洪峰、阈值判别和精度只统计预报期。</template>
            <template v-else>旧版全场统计，含校正期。请重新起报以查看未来洪峰。</template>
          </div>
          <div class="stats">
            <article>
              <i><CloudRain /></i>
              <p>累计面雨量</p>
              <strong>{{ fmt(total, 1) }}</strong> mm
            </article>
            <article>
              <i><Waves /></i>
              <p>{{ result ? "预报" : "实测" }}洪峰</p>
              <strong>{{ fmt(peaks) }}</strong> m³/s
            </article>
            <article>
              <i><Timer /></i>
              <p>峰现时间</p>
              <strong>{{ peakAt.slice(5, 16) || "—" }}</strong>
            </article>
            <article :class="{ warning: peaks != null && peaks >= limits[0] }">
              <i><Activity /></i>
              <p>洪峰判别</p>
              <strong>{{ level }}</strong>
            </article>
          </div>
          <div class="split">
            <section class="panel chart">
              <div class="line">
                <h3>雨量与流量过程</h3>
                <button
                  class="ghost"
                  v-if="entry"
                  @click="act(() => download('chart.svg'))"
                >
                  <Download />导出图表</button
                ><span v-else class="tag">输入预览</span>
              </div>
              <p>{{ input.time[0] }}　至　{{ input.time.at(-1) }}</p>
              <Hydrograph
                v-if="result || input.obs"
                :input="input"
                :result="result"
                :limits="limits"
                :other="compare"
              />
              <div v-else class="empty">
                本批次无实测流量，起报后可查看模拟过程线。
              </div>
              <div v-if="entry" :key="entry.id" class="line">
                <small>同场次对比</small>
                <select
                  @change="
                    act(() =>
                      compareRun(($event.target as HTMLSelectElement).value),
                    )
                  "
                >
                  <option value="">不叠加其他预报</option>
                  <option
                    v-for="j in jobs.filter(
                      (j) =>
                        j.dataset === dataset &&
                        j.status === 'done' &&
                        j.id !== entry?.id,
                    )"
                    :key="j.id"
                    :value="j.id"
                  >
                    {{ stamp(j.created) }} · v{{ j.version }}
                  </option>
                </select>
              </div>
            </section>
            <div class="sidecards">
              <section class="panel">
                <h3>{{ result ? "精度评价" : "起报信息" }}</h3>
                <template v-if="result">
                  <div class="pair">
                    <span>确定性系数 DC</span><b>{{ fmt(metrics?.DC, 4) }}</b>
                  </div>
                  <div class="pair">
                    <span>RMSE</span><b>{{ fmt(metrics?.RMSE) }} m³/s</b>
                  </div>
                  <div class="pair">
                    <span>峰值误差</span><b>{{ fmt(metrics?.peak_pct) }} %</b>
                  </div>
                  <div class="pair">
                    <span>峰时差</span><b>{{ metrics?.peak_lag_h ?? "—" }} h</b>
                  </div>
                  <p v-if="partial">未来流量尚无实测，预报期指标暂缺。</p>
                  <p v-else-if="!metrics">实测缺失或无方差，无法评价。</p>
                  <p v-if="result.observed_metrics">仅历史未校正段 · DC {{fmt(result.observed_metrics.DC,4)}}，RMSE {{fmt(result.observed_metrics.RMSE)}} m³/s</p>
                </template>
                <template v-else
                  ><div class="pair">
                    <span>数据批次</span><b>{{ batch?.name }}</b>
                  </div>
                  <div class="pair">
                    <span>时段数量</span><b>{{ input.time.length }}</b>
                  </div>
                  <div class="pair">
                    <span>数据质控</span><b class="good">已通过</b>
                  </div>
                  <div class="pair">
                    <span>模型版本</span><b>{{ current?.model }}</b>
                  </div></template
                >
              </section>
              <section class="panel">
                <h3>防汛特征值</h3>
                <div class="pair">
                  <span><i class="flag"></i>警戒流量</span
                  ><b>{{ limits[0] }} m³/s</b>
                </div>
                <div class="pair">
                  <span><i class="flag red"></i>保证流量</span
                  ><b>{{ limits[1] }} m³/s</b>
                </div>
                <small>虚拟流域数据，仅供教学使用。</small>
              </section>
            </div>
          </div>
          <section v-if="result?.ensemble" class="panel">
            <h3>集合预报 · 15 组情景</h3>
            <p>
              阴影为逐时段 P05 至 P95 的情景分位区间，非统计置信区间。达到警戒
              {{ result.ensemble.above[0] }} 组，达到保证
              {{ result.ensemble.above[1] }} 组。
            </p>
            <div class="members">
              <span v-for="m in result.ensemble.members" :key="m.id"
                >{{ m.id }} <b>{{ fmt(m.peak, 1) }}</b> m³/s</span
              >
            </div>
          </section>
          <section v-if="result?.corrections?.length" class="panel">
            <h3>滚动校正记录</h3>
            <p>
              前
              {{
                result.corrections.length
              }}
              个时段用实测流量更新下一时段河道出口初态。
            </p>
            <div class="table">
              <table>
                <thead>
                  <tr>
                    <th>时间</th>
                    <th>原流量</th>
                    <th>实测</th>
                    <th>更新值 (m³/s)</th>
                  </tr>
                </thead>
                <tbody>
                  <tr v-for="c in result.corrections" :key="c.time">
                    <td>{{ c.time }}</td>
                    <td>{{ fmt(c.before) }}</td>
                    <td>{{ c.obs }}</td>
                    <td>{{ fmt(c.after) }}</td>
                  </tr>
                </tbody>
              </table>
            </div>
          </section>
        </template>
        <section v-if="page === 1" class="panel">
          <div class="line">
            <h3>数据批次 · {{ datasets.length }}</h3>
            <small>上次巡检 {{ stamp(monitor.patrol) }}</small>
          </div>
          <div class="table">
            <table>
              <thead>
                <tr>
                  <th>批次名称</th>
                  <th>入库时间</th>
                  <th>实测 / 总时段</th>
                  <th>质控状态</th>
                  <th>操作</th>
                </tr>
              </thead>
              <tbody>
                <tr v-for="d in datasets" :key="d.id">
                  <td>{{ d.name }}</td>
                  <td>{{ stamp(d.created) }}</td>
                  <td>{{ d.observed }} / {{ d.n }}</td>
                  <td>
                    <span
                      class="tag"
                      :class="d.issues.length ? 'danger' : 'green'"
                      >{{
                        d.issues.length ? d.issues.length + " 处异常" : "通过"
                      }}</span
                    >
                  </td>
                  <td>
                    <button class="link" @click="act(() => inspect(d.id))">
                      详情</button
                    ><button
                      class="link"
                      v-if="role !== 'chief'"
                      @click="act(() => editData(d.id))"
                    >
                      订正</button
                    ><button
                      v-if="!d.issues.length"
                      class="link"
                      @click="
                        act(async () => {
                          await choose(d.id);
                          go(0);
                        })
                      "
                    >
                      载入
                    </button>
                  </td>
                </tr>
              </tbody>
            </table>
          </div>
        </section>
        <section v-if="page === 2 || page === 4" class="panel">
          <div class="line">
            <h3>
              {{ page === 4 ? "复核清单" : "历史预报" }} · {{ records.length }}
            </h3>
            <div class="actions">
              <input
                v-model="query"
                placeholder="搜索场次、方案或编号"
              /><select v-model="filter">
                <option value="all">全部状态</option>
                <option value="done">待复核</option>
                <option value="issued">已签发</option>
                <option v-if="page === 2" value="failed">失败</option>
              </select>
            </div>
          </div>
          <p v-if="page === 4">
            打开记录核对过程线和误差，值班长可填写意见并签发。签发后才可下载预报产品。
          </p>
          <div class="table">
            <table>
              <thead>
                <tr>
                  <th>预报批次</th>
                  <th>起报时间</th>
                  <th>方案版本</th>
                  <th>洪峰 (m³/s)</th>
                  <th>DC</th>
                  <th>状态</th>
                  <th></th>
                </tr>
              </thead>
              <tbody>
                <tr v-for="j in records" :key="j.id">
                  <td>
                    {{ j.name
                    }}<small
                      >{{ j.id.slice(0, 8) }}
                      {{ j.purpose === "replay" ? "· 回放" : j.purpose === "retry" ? "· 重试" : "" }}</small
                    >
                  </td>
                  <td>{{ stamp(j.created) }}</td>
                  <td>{{ j.scheme_name }} v{{ j.version }}</td>
                  <td>{{ fmt(j.peak) }}</td>
                  <td>{{ fmt(j.dc, 4) }}</td>
                  <td>
                    <span
                      class="tag"
                      :class="
                        j.issued
                          ? 'green'
                          : j.status === 'failed'
                            ? 'danger'
                            : ''
                      "
                      >{{ j.issued ? "已签发" : j.purpose === "replay" && j.status === "done" ? "已回放" : statuses[j.status] }}</span
                    >
                  </td>
                  <td>
                    <button class="link" @click="act(() => show(j.id))">
                      查看 <ArrowUpRight />
                    </button>
                  </td>
                </tr>
              </tbody>
            </table>
          </div>
          <div v-if="!records.length" class="empty">暂无符合条件的预报记录</div>
        </section>
        <template v-if="page === 3">
          <div class="note" v-if="role !== 'admin'">
            仅管理员可新增、归档和切换方案。启用旧版本即可回滚。
          </div>
          <section v-for="s in schemes" :key="s.id" class="panel">
            <div class="line">
              <h3>
                {{ s.current.name }}　<span
                  class="tag"
                  :class="{ green: s.active }"
                  >{{ s.active ? "当前启用" : "备用" }}</span
                >
              </h3>
              <div v-if="role === 'admin'" class="actions">
                <button @click="editScheme(s)"><Plus />新建版本</button
                ><button v-if="!s.active" @click="act(() => change(s))">
                  <Trash2 />归档
                </button>
              </div>
            </div>
            <div class="table">
              <table>
                <thead>
                  <tr>
                    <th>版本</th>
                    <th>模型</th>
                    <th>数据源</th>
                    <th>定时起报</th>
                    <th>说明</th>
                    <th>保存时间</th>
                    <th></th>
                  </tr>
                </thead>
                <tbody>
                  <tr v-for="v in s.versions" :key="v.version">
                    <td>v{{ v.version }}</td>
                    <td>{{ v.config.model }}</td>
                    <td>
                      {{
                        datasets.find((d) => d.id === v.config.dataset)?.name
                      }}
                    </td>
                    <td>
                      {{
                        v.config.interval_minutes
                          ? v.config.interval_minutes + " 分钟"
                          : "手动"
                      }}
                    </td>
                    <td>{{ v.config.note }}</td>
                    <td>{{ stamp(v.created) }}</td>
                    <td>
                      <button
                        class="link"
                        @click="
                          draft = v.config;
                          modal = '方案参数';
                        "
                      >
                        参数
                      </button>
                      <button
                        class="link"
                        v-if="
                          role === 'admin' &&
                          (!s.active || s.selected !== v.version)
                        "
                        @click="act(() => change(s, v.version))"
                      >
                        {{
                          s.active && s.selected > v.version ? "回滚" : "启用"
                        }}
                      </button>
                    </td>
                  </tr>
                </tbody>
              </table>
            </div>
          </section></template
        >
        <template v-if="page === 5">
          <section class="panel">
            <div class="line">
              <h3>运行日报</h3>
              <small>最近巡检 {{ stamp(monitor.patrol) }}</small>
            </div>
            <div class="table">
              <table>
                <thead>
                  <tr>
                    <th>日期</th>
                    <th>任务总数</th>
                    <th>计算成功</th>
                    <th>计算失败</th>
                    <th>最长计算耗时</th>
                  </tr>
                </thead>
                <tbody>
                  <tr v-for="d in monitor.daily" :key="d.day">
                    <td>{{ d.day }}</td>
                    <td>{{ d.total }}</td>
                    <td>{{ d.done }}</td>
                    <td>{{ d.failed }}</td>
                    <td>{{ fmt(d.max_seconds, 3) }} s</td>
                  </tr>
                </tbody>
              </table>
            </div>
          </section>
          <section class="panel">
            <h3>操作留痕</h3>
            <div class="table">
              <table>
                <thead>
                  <tr>
                    <th>时间</th>
                    <th>操作人</th>
                    <th>操作</th>
                    <th>对象</th>
                    <th>详情</th>
                  </tr>
                </thead>
                <tbody>
                  <tr v-for="l in logs" :key="l.id">
                    <td>{{ stamp(l.at) }}</td>
                    <td>{{ roles[l.actor] || "系统" }}</td>
                    <td>{{ l.action }}</td>
                    <td>{{ l.target.slice(0, 12) }}</td>
                    <td>{{ l.detail }}</td>
                  </tr>
                </tbody>
              </table>
            </div>
          </section>
        </template>
        <footer>
          青河流域洪水预报系统　·　课程虚拟数据　/　不用于实际防汛决策
        </footer>
      </div>
    </main>
    <div v-if="modal" class="overlay" @click.self="modal = ''">
      <section class="panel dialog" role="dialog" :aria-label="modal">
        <div class="line">
          <h3>{{ modal }}</h3>
          <button class="ghost" @click="modal = ''"><X /></button>
        </div>
        <template v-if="modal === '方案已变更'">
          <p>{{ draft.message }}。未创建预报任务，原水文批次已保留。</p>
          <div class="pair"><span>原选择</span><b>{{ draft.before.name }} · v{{ draft.before.version }}</b></div>
          <div class="pair"><span>最新选择</span><b>{{ current.name }} · v{{ current.version }}</b></div>
          <button class="primary" @click="modal=''">返回核对后再起报</button>
        </template>
        <template v-if="modal === '值班消息'">
          <div v-for="a in alerts" class="message" :key="a.id">
            <span class="tag">{{ a.kind }}</span> {{ a.message
            }}<small>{{ stamp(a.at) }}</small>
          </div>
          <p v-if="!alerts.length">暂无消息</p></template
        >
        <form v-if="modal === '导入水文数据'" @submit.prevent="act(upload)">
          <label>批次名称<input v-model="name" required /></label>
          <label
            >选择 UTF-8 文件，或编辑下方示例<input
              type="file"
              accept=".csv"
              @change="
                async (e: Event) => {
                  const f = (e.target as HTMLInputElement).files?.[0];
                  if (f) {
                    raw = await f.text();
                    name = f.name;
                  }
                }
              "
          /></label>
          <label
            >未来时段的实测流量可在行末连续留空，雨量和蒸发量仍须完整。<textarea v-model="raw" rows="7" required></textarea>
          </label>
          <label
            >期初状态 JSON<textarea
              v-model="state"
              rows="5"
              required
            ></textarea>
          </label>
          <button class="primary" :disabled="busy">校验并入库</button>
        </form>
        <template v-if="modal === '批次详情'"
          ><h4>{{ draft.name }}</h4>
          <div v-for="(i, n) in draft.issues" :key="n" class="note danger">
            第 {{ i.line }} 行　{{ i.field }} · {{ i.reason }}
          </div>
          <pre>{{ draft.state }}</pre>
          <pre>{{ draft.raw }}</pre>
          <button @click="saveCsv()">下载原始数据</button></template
        >
        <template v-if="modal === '任务详情' && entry"
          ><p>{{ entry.id }}</p>
          <div class="note" v-if="entry.error">{{ entry.error }}</div>
          <button
            v-if="entry.status === 'failed' && role !== 'admin'"
            @click="act(() => compute(entry?.id))"
          >
            按快照重试
          </button>
          <p>快照 SHA-256</p>
          <pre>{{ entry.snapshot_hash }}</pre>
          <pre>{{ JSON.stringify(entry.snapshot, null, 2) }}</pre>
        </template>
        <form v-if="modal === '复核签发'" @submit.prevent="act(issue)">
          <p>
            {{ entry?.snapshot.name }} · 洪峰 {{ fmt(peaks) }} m³/s ·
            {{ peakAt }}
          </p>
          <label
            >复核意见<textarea
              v-model="comment"
              required
              rows="4"
              maxlength="300"
            ></textarea>
          </label>
          <button class="primary" :disabled="busy || !comment.trim()">
            确认签发
          </button>
        </form>
        <form
          v-if="modal === '新增方案' || modal === '新建版本'"
          @submit.prevent="act(writeScheme)"
        >
          <label>方案名称<input v-model="draft.name" required /></label
          ><label
            >默认数据源<select v-model="draft.dataset">
              <option v-for="d in candidates" :key="d.id" :value="d.id">
                {{ d.name }}
              </option>
            </select></label
          >
          <label
            >定时起报间隔（分钟，0 为关闭）<input
              type="number"
              min="0"
              max="10080"
              v-model.number="draft.interval_minutes"
              required
          /></label>
          <div class="params">
            <label v-for="(v, k) in draft.params" :key="k"
              >{{ k }} <small>{{ overview.ranges[k]?.join(" – ") }}</small
              ><input
                type="number"
                step="any"
                v-model.number="draft.params[k]"
                required
            /></label>
          </div>
          <label>变更说明<input v-model="draft.note" required /></label>
          <button class="primary" :disabled="busy">
            {{ busy ? "回归检查中…" : "检查四场回归并保存" }}
          </button>
        </form>
        <pre v-if="modal === '方案参数'">{{
          JSON.stringify(draft, null, 2)
        }}</pre>
      </section>
    </div>
  </div>
</template>
