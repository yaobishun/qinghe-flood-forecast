<script setup lang="ts">
import { ref, computed, watch, onBeforeUnmount } from "vue";
import {
  Search,
  ArrowUpRight,
  ChevronLeft,
  ChevronRight,
  RefreshCw,
} from "lucide-vue-next";
type Row = Record<string, any>;
const props = defineProps<{
  review: boolean;
  request: (path: string) => Promise<any>;
  pulse: number;
  reset: number;
}>();
const emit = defineEmits<{ open: [id: string] }>();
const keyword = ref(""),
  status = ref("all"),
  start = ref(""),
  end = ref("");
const page = ref(1),
  size = ref(10),
  total = ref(0),
  anchor = ref<number>();
const pages = computed(() => Math.max(1, Math.ceil(total.value / size.value)));
const records = ref<Row[]>([]),
  failure = ref(""),
  loading = ref(false);
const visible = computed(() =>
  Array.from(
    { length: Math.min(5, pages.value) },
    (_, n) => Math.max(1, Math.min(page.value - 2, pages.value - 4)) + n,
  ),
);
const states: Record<string, string> = {
  done: "待复核",
  running: "计算中",
  queued: "排队中",
  failed: "失败",
};
const fmt = (n: number | null, d = 2) => (n == null ? "—" : n.toFixed(d));
const label = (j: Row) =>
  j.issued
    ? "已签发"
    : j.purpose === "replay" && j.status === "done"
      ? "已回放"
      : states[j.status];
let serial = 0,
  timer = 0;
async function read(n = 1, fresh = false, passive = false) {
  const token = ++serial;
  if (!passive) loading.value = true;
  const params = new URLSearchParams({
    page: String(n),
    page_size: String(size.value),
    q: keyword.value.trim(),
    status: status.value,
    review: String(props.review),
  });
  if (start.value) params.set("start", start.value);
  if (end.value) params.set("end", end.value);
  if (!fresh && anchor.value != null)
    params.set("anchor", String(anchor.value));
  try {
    const data = await props.request("forecasts/page?" + params);
    if (token !== serial) return;
    records.value = data.items;
    total.value = data.total;
    page.value = data.page;
    anchor.value = data.anchor;
    failure.value = "";
  } catch (e: any) {
    if (token === serial) failure.value = e.message;
  } finally {
    if (token === serial) loading.value = false;
  }
}
function resetFilters() {
  keyword.value = "";
  status.value = "all";
  start.value = "";
  end.value = "";
  read(1, true);
}
watch([keyword, status, start, end, size], () => {
  ++serial;
  loading.value = true;
  window.clearTimeout(timer);
  timer = window.setTimeout(() => read(1, true), 230);
});
watch(
  () => props.pulse,
  () => {
    if (!loading.value) read(page.value, page.value === 1, true);
  },
);
watch(
  () => props.reset,
  () => read(1, true),
);
onBeforeUnmount(() => {
  ++serial;
  window.clearTimeout(timer);
});
read(1, true);
</script>

<template>
  <section class="panel history-panel">
    <div class="line">
      <h3>
        {{ review ? "复核清单" : "历史预报" }}
        <span class="record-count">{{ total }} 条</span>
      </h3>
      <button class="ghost" @click="read(1, true)" :disabled="loading">
        <RefreshCw />获取最新
      </button>
    </div>
    <p v-if="review">
      值班长可核对曲线并签发正式预报。历史回放单独保存在预报记录中。
    </p>
    <div class="record-filters">
      <label class="find"
        ><Search /><input
          v-model="keyword"
          maxlength="100"
          placeholder="搜索场次、方案或编号"
          aria-label="搜索预报"
      /></label>
      <select v-model="status" aria-label="预报状态">
        <option value="all">全部状态</option>
        <option value="pending">待复核</option>
        <option value="issued">已签发</option>
        <template v-if="!review"
          ><option value="replay">历史回放</option>
          <option value="failed">失败</option>
          <option value="queued">排队中</option>
          <option value="running">计算中</option></template
        >
      </select>
      <input
        type="date"
        v-model="start"
        aria-label="起报开始日期"
        :max="end || undefined"
      />
      至
      <input
        type="date"
        v-model="end"
        aria-label="起报结束日期"
        :min="start || undefined"
      />
      <button class="link" @click="resetFilters">重置</button>
    </div>
    <div v-if="failure" class="note danger">{{ failure }}</div>
    <template v-else>
      <div class="table" :aria-busy="loading">
        <table>
          <thead>
            <tr>
              <th>预报批次</th>
              <th>起报时间</th>
              <th>方案版本</th>
              <th>洪峰 (m³/s)</th>
              <th>DC</th>
              <th>状态</th>
              <th>操作</th>
            </tr>
          </thead>
          <tbody>
            <tr v-for="j in records" :key="j.id">
              <td :title="j.name">
                {{ j.name
                }}<small
                  >{{ j.id.slice(0, 8) }}
                  {{
                    j.purpose === "replay"
                      ? "· 回放"
                      : j.purpose === "retry"
                        ? "· 重试"
                        : ""
                  }}</small
                >
              </td>
              <td>{{ j.created.slice(0, 19).replace("T", " ") }}</td>
              <td :title="j.scheme_name">
                {{ j.scheme_name }} v{{ j.version }}
              </td>
              <td>{{ fmt(j.peak) }}</td>
              <td>{{ fmt(j.dc, 4) }}</td>
              <td>
                <span
                  class="tag"
                  :class="{
                    green: j.issued,
                    danger: j.status === 'failed',
                    muted: j.purpose === 'replay',
                  }"
                  >{{ label(j) }}</span
                >
              </td>
              <td>
                <button class="link" @click="emit('open', j.id)">
                  查看 <ArrowUpRight />
                </button>
              </td>
            </tr>
          </tbody>
        </table>
      </div>
      <div v-if="!records.length" class="empty">
        {{ loading ? "查询中…" : "暂无符合条件的预报记录" }}
      </div>
      <div class="pager">
        <small>第 {{ page }} / {{ pages }} 页 · 共 {{ total }} 条</small>
        <select v-model.number="size" aria-label="每页条数">
          <option v-for="n in [10, 20, 50, 100]" :key="n" :value="n">
            {{ n }} 条 / 页
          </option>
        </select>
        <div class="pager-controls">
          <button
            aria-label="上一页"
            :disabled="loading || page <= 1"
            @click="read(page - 1)"
          >
            <ChevronLeft />
          </button>
          <button
            v-for="n in visible"
            :key="n"
            :disabled="loading"
            :class="{ primary: page === n }"
            :aria-current="page === n ? 'page' : undefined"
            @click="read(n)"
          >
            {{ n }}
          </button>
          <button
            aria-label="下一页"
            :disabled="loading || page >= pages"
            @click="read(page + 1)"
          >
            <ChevronRight />
          </button>
        </div>
        <label class="jump"
          >跳至<input
            type="number"
            :value="page"
            min="1"
            :max="pages"
            aria-label="跳至页码"
            @change="
              read(
                Math.min(
                  pages,
                  Math.max(
                    1,
                    Math.floor(
                      Number(($event.target as HTMLInputElement).value) || 1,
                    ),
                  ),
                ),
              )
            "
        /></label>
      </div>
    </template>
  </section>
</template>
<style scoped>
.record-count {
  font-size: 13px;
  color: var(--muted);
  font-weight: 400;
  margin-left: 8px;
}
.record-filters,
.pager,
.pager-controls,
.jump {
  display: flex;
  align-items: center;
  gap: 10px;
  flex-wrap: wrap;
  color: var(--muted);
}
.record-filters {
  margin-top: 20px;
  font-size: 13px;
}
.find {
  position: relative;
  flex: 1;
  min-width: 185px;
}
.find svg {
  position: absolute;
  left: 12px;
  top: 11px;
}
.find input {
  padding-left: 38px;
}
.pager {
  margin-top: 18px;
  font-size: 13px;
}
.pager small {
  margin-right: auto;
}
.pager-controls {
  gap: 4px;
}
.pager-controls button,
.pager select,
.pager input {
  min-height: 32px;
  height: 32px;
  min-width: 32px;
  padding: 4px 8px;
}
.jump {
  flex-direction: row;
  gap: 7px;
}
.jump input {
  width: 58px;
}
.tag.muted {
  color: #55687c;
  background: #edf2f7;
}
.table[aria-busy="true"] {
  opacity: 0.6;
}
@media (max-width: 660px) {
  .find {
    flex-basis: 100%;
  }
  .record-filters input[type="date"] {
    width: 135px;
  }
  .pager-controls {
    gap: 2px;
  }
}
</style>
