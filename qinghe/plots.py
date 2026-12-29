"""无图形界面也可导出高分辨率过程图。"""
import matplotlib
matplotlib.use("Agg")
from matplotlib import pyplot as plt
from matplotlib.ticker import MaxNLocator
import numpy as np

from .data import OUT, rows

NAVY,TEAL,GOLD,BLUE,GREY = "#173754","#008574","#C26D28","#78A8CB","#546D7B"
FIG = OUT/"figures"


def setup():
    FIG.mkdir(parents=True,exist_ok=True)
    plt.rcParams.update({"font.family":"sans-serif","font.sans-serif":["Microsoft YaHei","SimHei",
        "PingFang SC","Noto Sans CJK SC","DejaVu Sans"],"axes.unicode_minus":False,
        "font.size":10.5,"axes.spines.top":False,"axes.spines.right":False,
        "axes.edgecolor":"#A9BDC5","axes.linewidth":.7,"axes.labelcolor":NAVY,
        "text.color":NAVY,"xtick.color":GREY,"ytick.color":GREY,
        "legend.frameon":False,"legend.fontsize":10,"xtick.major.size":3,"ytick.major.size":3})


def finish(fig, name):
    fig.savefig(FIG/(name+".png"),dpi=290,facecolor="white")
    plt.close(fig)


def grid(ax):
    ax.grid(axis="y",color="#DDE7EB",lw=.7)
    ax.set_axisbelow(True)
    ax.yaxis.set_major_locator(MaxNLocator(nbins=4, min_n_ticks=3))


def ticks(ax, series):
    ids = np.arange(0,len(series),4)
    ax.set_xticks(ids+1,[series[i]["time"][5:10] for i in ids])
    ax.set_xlim(.4,len(series)+.6)


def hydro(ax, series):
    x = np.arange(1,len(series)+1)
    for key, color, label, style in [("initial",GOLD,"初值模拟",dict(lw=1.65,ls="--")),
        ("Q",TEAL,"率定后模拟",dict(lw=2.35)),
        ("obs",NAVY,"实测",dict(lw=.8,marker="o",ms=4,mfc="white",mew=1.15))]:
        ax.plot(x,[r[key] for r in series],color=color,label=label,**style)
    ticks(ax,series)
    grid(ax)
    ax.set_ylim(bottom=0)
    ax.set_ylabel("流量 (m³/s)")


def curves(bundle):
    fig,axes = plt.subplots(3,1,figsize=(8.2,7.4))
    fig.subplots_adjust(left=.112,right=.985,bottom=.06,top=.896,hspace=.64)
    for j,e in enumerate(bundle):
        d=e["series"]
        if j<3:
            ax=axes[j]
            hydro(ax,d)
            ax.set_title("第%d场    DC %.4f     RMSE %.2f m³/s"%(j+1,e["score"]["DC"],e["score"]["RMSE"]),
                         loc="left",fontsize=11,pad=6,color=NAVY)
        single,(rain,flow)=plt.subplots(2,1,figsize=(8.2,4.1),gridspec_kw={"height_ratios":[1,2.9]})
        single.subplots_adjust(left=.115,right=.985,top=.961,bottom=.105,hspace=.15)
        rain.bar(np.arange(1,len(d)+1),[r["P"] for r in d],color=BLUE,width=.76)
        rain.set_xlim(.4,len(d)+.6)
        rain.invert_yaxis()
        rain.set_xticks([])
        rain.spines["bottom"].set_visible(False)
        rain.spines["top"].set_visible(True)
        rain.set_ylabel("面雨量 (mm)")
        rain.yaxis.set_major_locator(MaxNLocator(3))
        hydro(flow,d)
        flow.legend(loc="upper right")
        finish(single,e["name"])
    fig.legend(*axes[0].get_legend_handles_labels(),loc="upper center",ncol=3)
    finish(fig,"train")


def residuals(series):
    fig,(a,b) = plt.subplots(1,2,figsize=(8.2,2.9),gridspec_kw={"width_ratios":[.92,1.24]})
    fig.subplots_adjust(left=.09,right=.975,top=.84,bottom=.24,wspace=.28)
    a.set_title("峰顶流量对比  (m³/s)",loc="left",fontsize=11)
    x = np.arange(12,17)
    for k,c,l in (("obs",NAVY,"实测"),("Q",TEAL,"模拟")):
        y = [r[k] for r in series[11:16]]
        a.plot(x,y,"o-",color=c,lw=1.9,ms=5,mfc="white" if k=="obs" else c,label=l)
    a.set_xticks(x)
    a.set_ylim(245,430)
    a.legend(ncol=2,loc="lower center",borderpad=0,handlelength=1.25)
    b.set_title("逐时段误差  (m³/s)",loc="left",fontsize=11)
    errors=np.array([r["error"] for r in series])
    b.bar(range(1,41),errors,color=np.where(errors>=0,GOLD,BLUE),width=.82)
    b.axhline(0,color=NAVY,lw=.65)
    b.set_xlim(.3,40.7)
    b.set_xticks([1,8,14,20,26,32,40])
    b.set_ylim(-10,16)
    for ax in (a,b):
        ax.set_xlabel("时段序号")
        grid(ax)
    finish(fig,"errors")


def sensitivity():
    d = rows(OUT/"sensitivity.csv")[:8][::-1]
    fig,ax=plt.subplots(figsize=(8.2,3.65))
    fig.subplots_adjust(left=.103,right=.965,bottom=.205,top=.96)
    y = np.arange(len(d))
    for sign,offset,c,label in [("minus",.18,BLUE,"向下扰动"),("plus",-.18,TEAL,"向上扰动")]:
        ax.barh(y+offset,[float(r["delta_"+sign])*1000 for r in d],height=.31,color=c,label=label)
    ax.set_yticks(y,[r["parameter"] for r in d])
    ax.grid(axis="x",color="#E1E9ED")
    ax.set_axisbelow(True)
    ax.legend(loc="center right")
    ax.set_xlabel("三场平均 DC 的下降量  (× 0.001)")
    finish(fig,"sensitivity")


def routing():
    d = rows(OUT/"event2.csv")
    fig,ax=plt.subplots(figsize=(8.2,3.4))
    fig.subplots_adjust(left=.112,right=.985,bottom=.14,top=.94)
    x = np.arange(1,len(d)+1)
    ax.stackplot(x,*[[float(r[k]) for r in d] for k in ("QG","QI","QS")],
                 labels=["地下","壤中","地表"],colors=["#536F96","#56ABAB","#BEDDEB"])
    ax.plot(x,[float(r["Q"]) for r in d],lw=2.2,color=GOLD,label="河道出口")
    ticks(ax,d)
    grid(ax)
    ax.legend(ncol=2,loc="upper right",columnspacing=1)
    ax.set_ylabel("流量 (m³/s)")
    finish(fig,"routing")


def draw(bundle):
    setup()
    curves(bundle)
    residuals(bundle[-1]["series"])
    sensitivity()
    routing()
