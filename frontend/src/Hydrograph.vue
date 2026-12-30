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
      itemStyle: { color: "#86b6ef", borderRadius: [0, 0, 2, 2] },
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
        "#93ceff",
        {
          stack: "band",
          areaStyle: { color: "rgba(92,170,248,.28)" },
          lineStyle: { opacity: 0 },
          tooltip: { show: false },
        },
      ),
    );
    series.push(
      line(
        "中位值",
        e.p50.map((v: number) => +v.toFixed(2)),
        "#9a63e1",
      ),
    );
  }
  if (q)
    series.push(
      line("预报流量", q, "#1d69df", {
        areaStyle: {
          color: new graphic.LinearGradient(0, 0, 0, 1, [
            { offset: 0, color: "#3687f93d" },
            { offset: 1, color: "#3687f900" },
          ]),
        },
      }),
    );
  if (d.obs)
    series.push(
      line("实测流量", d.obs, "#00a690", {
        lineStyle: { width: 2, color: "#00a690", type: q ? "dashed" : "solid" },
      }),
    );
  if (p.other)
    series.push(
      line(
        "对比预报",
        p.other.series.map((v: any) => +v.Q.toFixed(2)),
        "#9b67dd",
      ),
    );
  if (series[1])
    series[1].markLine = {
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
    const forecast = series.find((s) => s.name === "预报流量");
    forecast.markLine.data.push({
      xAxis: p.result.forecast_start,
      label: { formatter: "预报开始", position: "insideEndBottom" },
      lineStyle: { color: "#536681", type: "dotted" },
    });
  }
  const axis = {
    type: "category",
    data: d.time,
    axisTick: { show: false },
    axisLine: { show: false },
    boundaryGap: true,
    axisLabel: {
      color: "#71829a",
      hideOverlap: true,
      formatter: (s: string) => s.slice(5, 10) + " " + s.slice(11, 13) + "时",
    },
  };
  const y = {
    type: "value",
    nameLocation: "end",
    nameTextStyle: { color: "#74869f" },
    axisLabel: { color: "#74869f" },
    splitLine: { lineStyle: { color: "#e9eff6", type: "dashed" } },
  };
  chart.setOption(
    {
      animationDuration: 360,
      grid: [
        { top: 52, left: 59, right: 22, height: 58 },
        { top: 151, left: 59, right: 22, bottom: 62 },
      ],
      tooltip: {
        trigger: "axis",
        backgroundColor: "#102944",
        borderWidth: 0,
        textStyle: { color: "#fff", fontSize: 12 },
        confine: true,
      },
      axisPointer: { link: [{ xAxisIndex: "all" }] },
      legend: {
        top: 0,
        right: 6,
        itemWidth: 15,
        itemHeight: 8,
        textStyle: { color: "#536681" },
        data: series.map((s) => s.name).filter((n) => n !== "下界"),
      },
      dataZoom: [
        {
          type: "slider",
          xAxisIndex: [0, 1],
          height: 16,
          bottom: 6,
          borderColor: "transparent",
          backgroundColor: "#f2f6fb",
          fillerColor: "#bad8fc70",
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
  observer = new ResizeObserver(() => chart.resize());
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
