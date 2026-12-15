<script setup>
import { ref, computed, onMounted, nextTick, watch } from "vue";
import { ElButton } from "element-plus";
import "element-plus/es/components/button/style/css";
const samples = [
  "2025 年第二季度华南销售额比第一季度变化了多少？结合政策分析可能原因。",
  "2025 年第二季度华东销售额是多少？",
  "2025 年第二季度华南适用哪些营销政策？",
  "2025 年第二季度华北销售额环比如何，适用什么政策？",
];
const turns = ref([]),
  index = ref(-1),
  model = ref(""),
  busy = ref(false),
  error = ref(""),
  question = ref(""),
  plot = ref(null);
const current = computed(() => turns.value[index.value]);
const evidence = computed(() => current.value?.evidence || {});
const rows = computed(() =>
  [evidence.value.previous, evidence.value.current].filter(
    (x) => x?.cents != null,
  ),
);
const money = (x) =>
  "¥" + (x / 100).toLocaleString("zh-CN", { maximumFractionDigits: 2 });
let token = localStorage.getItem("session"),
  chart,
  observer;
async function api(path, data) {
  const r = await fetch("/api/" + path, {
    method: data ? "POST" : "GET",
    headers: {
      Authorization: "Bearer " + token,
      "Content-Type": "application/json",
    },
    body: JSON.stringify(data),
  });
  if (!r.ok)
    throw Error(
      r.status === 401
        ? "会话已过期，请新建分析。"
        : "请求失败，请检查服务状态。",
    );
  return r.json();
}
async function init(reset = false) {
  busy.value = true;
  error.value = "";
  try {
    if (!token || reset) {
      token = (await api("session", {})).token;
      localStorage.setItem("session", token);
    }
    const h = await api("history");
    turns.value = h.turns;
    index.value = h.turns.length - 1;
    model.value = h.model;
    question.value = "";
  } catch (e) {
    error.value = e.message;
  } finally {
    busy.value = false;
  }
}
async function ask(q) {
  if (!q.trim() || busy.value) return;
  busy.value = true;
  error.value = "";
  question.value = q;
  try {
    const result = await api("ask", { question: q });
    turns.value = [...turns.value, result].slice(-20);
    index.value = turns.value.length - 1;
    question.value = "";
  } catch (e) {
    error.value = e.message;
  } finally {
    busy.value = false;
  }
}
onMounted(() => init());
watch(current, async () => {
  observer?.disconnect();
  chart?.dispose();
  await nextTick();
  if (!plot.value || !rows.value.length) return;
  const snapshot = current.value;
  const { ec } = await import("./plot.js");
  if (snapshot !== current.value || !plot.value) return;
  chart = ec.init(plot.value);
  observer = new ResizeObserver(() => chart.resize());
  observer.observe(plot.value);
  chart.setOption({
    animation: false,
    grid: { top: 32, left: 64, right: 16, bottom: 32 },
    tooltip: { trigger: "axis", valueFormatter: (v) => money(v * 100) },
    xAxis: {
      type: "category",
      axisTick: { show: false },
      axisLine: { show: false },
      data: rows.value.map(
        (r) =>
          r.params[1].slice(0, 4) +
          " Q" +
          (1 + Math.floor((Number(r.params[1].slice(5, 7)) - 1) / 3)),
      ),
    },
    yAxis: {
      type: "value",
      splitNumber: 3,
      splitLine: { lineStyle: { color: "#e9edef", type: "dashed" } },
    },
    series: [
      {
        name: "销售额",
        type: "bar",
        barMaxWidth: 78,
        label: {
          show: true,
          position: "top",
          fontWeight: "bold",
          formatter: (p) => money(p.value * 100),
        },
        data: rows.value.map((r, i) => ({
          value: r.cents / 100,
          itemStyle: {
            color: i === rows.value.length - 1 ? "#087c70" : "#a4d8ca",
            borderRadius: [6, 6, 0, 0],
          },
        })),
      },
    ],
  });
});
</script>
<template>
  <header>
    <span class="logo">▥</span><b>观澜</b><span class="sep">经营分析工作台</span
    ><small>模拟电商数据</small><span class="model">●　{{ model }}</span>
  </header>
  <main>
    <aside>
      <el-button :disabled="busy" @click="init(true)">＋　新建分析</el-button>
      <h4>本次会话</h4>
      <p v-if="!turns.length">提问后可在这里回看结果</p>
      <button
        v-for="(t, i) in turns"
        :class="{ active: index === i }"
        @click="index = i"
      >
        {{ t.question }}
      </button>
      <h4>快捷提问</h4>
      <button v-for="(s, i) in samples" @click="ask(s)" :disabled="busy">
        ↗　{{
          [
            "销售额与政策联查",
            "华东季度销售额",
            "华南营销政策",
            "零基数环比分析",
          ][i]
        }}
      </button>
    </aside>
    <section>
      <div v-if="!current" class="intro">
        <div class="eyebrow">ENTERPRISE DATA AGENT</div>
        <h1>从一笔订单，到一季表现</h1>
        <p>查询季度销售额、比较环比变化，或结合当期营销政策分析。</p>
        <div class="cards">
          <button
            v-for="(s, i) in samples.slice(0, 3)"
            @click="ask(s)"
            :disabled="busy"
          >
            <em>0{{ i + 1 }}　{{ ["联合分析", "销售查询", "政策检索"][i] }}</em
            >{{ s }}<strong>↗</strong>
          </button>
        </div>
      </div>
      <article v-else :key="index">
        <div class="eyebrow">
          {{ current.model }}　 /　 第 {{ index + 1 }} 轮
        </div>
        <h2>{{ current.question }}</h2>
        <div v-if="rows.length" class="panel">
          <div>
            <em
              >{{ current.context.region }} · {{ current.context.year }} 年 Q{{
                current.context.quarter
              }}</em
            >
            <h3>季度销售额</h3>
            <b class="amount">{{
              evidence.current?.cents != null
                ? money(evidence.current.cents)
                : "暂无数据"
            }}</b>
            <p>
              {{
                current.answer
                  .split("\n")
                  .find((s) => s.startsWith("变化"))
                  ?.split(" [")[0]
              }}
            </p>
          </div>
          <div class="plot" ref="plot"></div>
        </div>
        <div class="answer">
          {{
            current.answer
              .replaceAll("[Q1]", "[查询 1]")
              .replaceAll("[Q2]", "[查询 2]")
          }}
        </div>
        <details v-if="current.trace.length">
          <summary>查看查询依据与工具步骤 · {{ current.trace.length }}</summary>
          <div v-for="s in current.trace">
            <b>{{
              {
                plan: "任务规划",
                sales: "只读查询",
                policy: "政策检索",
                writer: "分析建议",
              }[s.tool] || "路由校验"
            }}</b>
            <pre>{{ JSON.stringify(s, null, 2) }}</pre>
          </div>
        </details>
      </article>
      <footer>
        <p v-if="error" role="alert">{{ error }}</p>
        <div v-if="turns.at(-1)?.context.region" class="follow">
          接着最新一轮问
          <button
            v-for="r in ['华南', '华东', '华北'].filter(
              (x) => x !== turns.at(-1).context.region,
            )"
            :disabled="busy"
            @click="ask('那' + r + '呢？')"
          >
            那{{ r }}呢？
          </button>
        </div>
        <form @submit.prevent="ask(question)">
          <input
            v-model="question"
            :disabled="busy"
            maxlength="280"
            placeholder="输入地区、季度和指标，例如 2025 年第二季度华南销售额"
            aria-label="经营问题"
          /><el-button
            native-type="submit"
            :loading="busy"
            :disabled="!question.trim()"
            >{{ busy ? "分析中" : "提问 ↑" }}</el-button
          >
        </form>
        <small>会话保留最近 20 轮 · 仅支持只读查询 · 请勿输入敏感信息</small>
      </footer>
    </section>
  </main>
</template>
