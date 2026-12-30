<script setup lang="ts">
import { ref, onMounted, onBeforeUnmount, watch } from "vue";
import { init, use, graphic, type ECharts } from "echarts/core";
import { LineChart, BarChart } from "echarts/charts";
import {
  GridComponent,
  TooltipComponent,
  LegendComponent,
  MarkLineComponent,
  DataZoomComponent,
} from "echarts/components";
import { CanvasRenderer } from "echarts/renderers";
use([
  LineChart,
  BarChart,
  GridComponent,
  TooltipComponent,
  LegendComponent,
  MarkLineComponent,
  DataZoomComponent,
  CanvasRenderer,
]);
const p = defineProps<{
  input: any;
  result?: any;
  limits: number[];
  other?: any;
}>();
const el = ref<HTMLDivElement>();
let chart: ECharts, observer: ResizeObserver;
function render() {
  if (!chart || !p.input?.time?.length) return;
  const d = p.input,
    q = p.result?.series?.map((v: any) => +v.Q.toFixed(2)),
    e = p.result?.ensemble;
  const series: any[] = [
    {
      name: "面雨量",
      type: "bar",
      data: d.rain,
      itemStyle: { color: "#69afc6", borderRadius: [0, 0, 2, 2] },
      barMaxWidth: 13,
    },
  ];
  const line = (name: string, data: any, color: string, opt = {}) => ({
    name,
    data,
    type: "line",
    xAxisIndex: 1,
    yAxisIndex: 1,
    showSymbol: false,
    lineStyle: { color, width: 2.3 },
    itemStyle: { color },
    ...opt,
  });
  if (e) {
    series.push(
      line("下界", e.p05, "transparent", {
        stack: "band",
        silent: true,
        tooltip: { show: false },
      }),
    );
    series.push(
      line(
        "P05–P95",
        e.p95.map((v: number, i: number) => v - e.p05[i]),
        "#65b4a1",
        {
          stack: "band",
          areaStyle: { color: "rgba(47,177,148,.26)" },
          lineStyle: { opacity: 0 },
          tooltip: { show: false },
        },
      ),
    );
    series.push(
      line(
        "中位值",
        e.p50.map((v: number) => +v.toFixed(2)),
        "#715695",
      ),
    );
  }
  if (q)
    series.push(
      line("预报流量", q, "#00766f", {
        areaStyle: {
          color: new graphic.LinearGradient(0, 0, 0, 1, [
            { offset: 0, color: "#09ac893d" },
            { offset: 1, color: "#09ac8900" },
          ]),
        },
      }),
    );
  if (d.obs)
    series.push(
      line("实测流量", d.obs, "#c76b28", {
        lineStyle: { width: 2, color: "#c76b28", type: q ? "dashed" : "solid" },
      }),
    );
  if (p.other)
    series.push(
      line(
        "对比预报",
        p.other.series.map((v: any) => +v.Q.toFixed(2)),
        "#3462bb",
      ),
    );
  const forecast = series.find((s) => s.name === "预报流量");
  const target = forecast ?? series.find((s) => s.name === "实测流量");
  if (target)
    target.markLine = {
      symbol: "none",
      silent: true,
      data: p.limits
        .filter((v) => v < 1.35 * Math.max(...(q || []), ...(d.obs || [])))
        .map((v, i) => ({
          yAxis: v,
          lineStyle: { color: i ? "#df5b46" : "#ed9e30", type: "dashed" },
          label: {
            position: "insideEndTop",
            formatter: (i ? "保证 " : "警戒 ") + v,
          },
        })),
    };
  if (p.result?.forecast_count < d.time.length && p.result.forecast_start) {
    forecast.markLine.data.push({
      xAxis: p.result.forecast_start,
      label: { formatter: "预报开始", position: "insideEndBottom" },
      lineStyle: { color: "#476660", type: "dotted" },
    });
  }
  const narrow = (el.value?.clientWidth ?? 0) < 500;
  const axis = {
    type: "category",
    data: d.time,
    axisTick: { show: false },
    axisLine: { show: false },
    boundaryGap: true,
    axisLabel: {
      color: "#587370",
      hideOverlap: true,
      formatter: (s: string) => s.slice(5, 10) + " " + s.slice(11, 13) + "时",
    },
  };
  const y = {
    type: "value",
    nameLocation: "end",
    nameTextStyle: { color: "#587370" },
    axisLabel: { color: "#587370" },
    splitLine: { lineStyle: { color: "#deebe6", type: "dashed" } },
  };
  chart.setOption(
    {
      animationDuration: 360,
      grid: [
        {
          top: narrow ? 84 : 52,
          left: narrow ? 46 : 59,
          right: 18,
          height: narrow ? 45 : 58,
        },
        {
          top: narrow ? 172 : 151,
          left: narrow ? 46 : 59,
          right: 18,
          bottom: 62,
        },
      ],
      tooltip: {
        trigger: "axis",
        backgroundColor: "#0b3537",
        borderWidth: 0,
        textStyle: { color: "#fff", fontSize: 12 },
        confine: true,
      },
      axisPointer: { link: [{ xAxisIndex: "all" }] },
      legend: {
        top: 0,
        right: 6,
        left: narrow ? 6 : undefined,
        itemGap: narrow ? 7 : 12,
        itemWidth: 15,
        itemHeight: 8,
        textStyle: { color: "#476660" },
        data: series.map((s) => s.name).filter((n) => n !== "下界"),
      },
      dataZoom: [
        {
          type: "slider",
          xAxisIndex: [0, 1],
          height: 16,
          bottom: 6,
          borderColor: "transparent",
          backgroundColor: "#eff5f1",
          fillerColor: "#85cabb70",
          showDetail: false,
          brushSelect: false,
        },
      ],
      xAxis: [
        { ...axis, axisLabel: { show: false } },
        { ...axis, gridIndex: 1 },
      ],
      yAxis: [
        {
          ...y,
          name: "雨量 mm",
          inverse: true,
          nameLocation: "start",
          splitNumber: 2,
        },
        { ...y, name: "流量 m³/s", gridIndex: 1, splitNumber: 4 },
      ],
      series,
    },
    true,
  );
}
onMounted(() => {
  chart = init(el.value!);
  let narrow = el.value!.clientWidth < 500;
  observer = new ResizeObserver(() => {
    chart.resize();
    const next = el.value!.clientWidth < 500;
    if (next !== narrow) {
      narrow = next;
      render();
    }
  });
  observer.observe(el.value!);
  render();
});
watch(() => [p.input, p.result, p.other], render);
onBeforeUnmount(() => {
  observer?.disconnect();
  chart?.dispose();
});
</script>
<template>
  <div ref="el" class="graph" role="img" aria-label="面雨量及流量过程图"></div>
</template>
