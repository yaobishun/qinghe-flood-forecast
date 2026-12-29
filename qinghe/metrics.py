"""逐场评价，误差方向统一为模拟减实测。"""
import numpy as np


def evaluate(event, model):
    obs = np.asarray(event.obs,float)
    sim = np.asarray(model,float)
    if obs.shape != sim.shape or obs.ndim != 1 or not len(obs) or np.ptp(obs)==0:
        raise ValueError("观测序列长度不符或无方差，无法计算 DC")
    err = sim-obs
    ip, jp = int(obs.argmax()),int(sim.argmax())
    return dict(DC=1-float(err@err/np.sum((obs-obs.mean())**2)),
                RMSE=float(np.sqrt(np.mean(err**2))),MAE=float(np.abs(err).mean()),
                Bias=float(err.mean()),peak_obs=float(obs[ip]),peak_sim=float(sim[jp]),
                peak_pct=float((sim[jp]/obs[ip]-1)*100),peak_lag_h=(jp-ip)*event.dt,
                volume_pct=float((sim.sum()/obs.sum()-1)*100),
                volume_obs_10k=float(obs.sum()*event.dt*.36),
                volume_sim_10k=float(sim.sum()*event.dt*.36),
                peak_time_obs=str(event.time[ip]),peak_time_sim=str(event.time[jp]))
