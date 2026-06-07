<template>
  <view class="page">
    <view class="topbar">
      <view>
        <text class="eyebrow">Weekend4Go</text>
        <text class="title">周末安排</text>
      </view>
      <view class="status-pill" :class="{ active: plan }">
        <text>{{ plan ? "已生成" : "待规划" }}</text>
      </view>
    </view>

    <view class="composer">
      <view class="scenario-row">
        <button
          v-for="item in presets"
          :key="item.label"
          class="preset"
          :class="{ selected: message === item.message }"
          @click="message = item.message"
        >
          {{ item.label }}
        </button>
      </view>
      <textarea
        v-model="message"
        class="goal-input"
        maxlength="180"
        placeholder="说说今天下午想怎么安排"
      />
      <view class="action-row">
        <button class="primary" :disabled="loading" @click="handlePlan">
          {{ loading ? "生成中" : "生成方案" }}
        </button>
        <button class="secondary" :disabled="!plan || executing" @click="handleExecute">
          {{ executing ? "执行中" : "确认执行" }}
        </button>
      </view>
    </view>

    <view v-if="error" class="notice error">
      <text>{{ error }}</text>
    </view>

    <view v-if="plan" class="summary">
      <view>
        <text class="summary-title">{{ plan.title }}</text>
        <text class="summary-meta">{{ plan.start_time }} - {{ plan.end_time }} | {{ plan.budget_note }}</text>
      </view>
      <text class="share">{{ plan.share_message }}</text>
    </view>

    <view v-if="plan" class="section">
      <view v-for="(step, index) in plan.steps" :key="step.place_id" class="step-card">
        <view class="step-index">{{ index + 1 }}</view>
        <view class="step-body">
          <text class="step-time">{{ step.start_time }} - {{ step.end_time }}</text>
          <text class="step-title">{{ step.title }}：{{ step.place_name }}</text>
          <text class="step-desc">{{ step.description }}</text>
          <text class="step-meta">预计 {{ step.cost }} 元</text>
          <text v-if="step.route_from_previous" class="step-meta">{{ step.route_from_previous.summary }}</text>
          <view v-if="step.actions.length" class="tag-row">
            <text v-for="action in step.actions" :key="action" class="tag">{{ action }}</text>
          </view>
        </view>
      </view>
    </view>

    <view v-if="plan" class="two-col">
      <view class="panel">
        <text class="panel-title">风险与备选</text>
        <text v-for="item in plan.warnings" :key="item" class="line">- {{ item }}</text>
        <text class="line">- {{ plan.backup_plan }}</text>
      </view>
      <view class="panel">
        <text class="panel-title">工具轨迹</text>
        <scroll-view scroll-y class="trace-list">
          <text v-for="(call, index) in plan.tool_trace" :key="`${call.tool}-${index}`" class="trace">
            {{ index + 1 }}. {{ call.tool }} -> {{ call.status }}
          </text>
        </scroll-view>
      </view>
    </view>

    <view v-if="execution" class="panel execution-panel">
      <text class="panel-title">执行结果</text>
      <text v-for="action in execution.actions" :key="action.reference_id" class="line">
        - {{ action.summary }}（{{ action.reference_id }}）
      </text>
      <text class="idempotency">幂等键：{{ execution.idempotency_key }}</text>
    </view>
  </view>
</template>

<script setup>
import { ref } from "vue";
import { createPlan, executePlan } from "../../utils/api";

const presets = [
  {
    label: "亲子半日",
    message: "今天下午想和老婆孩子出去玩几个小时，别离家太远，孩子5岁，老婆最近在减肥。",
  },
  {
    label: "朋友小聚",
    message: "今天下午4个人，2个男生2个女生，想轻松一点，有吃有玩，离家别太远。",
  },
];

const message = ref(presets[0].message);
const plan = ref(null);
const execution = ref(null);
const loading = ref(false);
const executing = ref(false);
const error = ref("");

async function handlePlan() {
  if (!message.value.trim()) {
    error.value = "先输入一句目标";
    return;
  }
  loading.value = true;
  error.value = "";
  execution.value = null;
  try {
    plan.value = await createPlan(message.value);
  } catch (err) {
    error.value = err.message;
  } finally {
    loading.value = false;
  }
}

async function handleExecute() {
  if (!plan.value) return;
  executing.value = true;
  error.value = "";
  try {
    const result = await executePlan(message.value);
    plan.value = result.plan;
    execution.value = result.execution;
  } catch (err) {
    error.value = err.message;
  } finally {
    executing.value = false;
  }
}
</script>

<style scoped>
.page {
  min-height: 100vh;
  padding: 24rpx;
  box-sizing: border-box;
}

.topbar,
.summary,
.composer,
.panel,
.step-card {
  border: 1px solid #dde3ea;
  border-radius: 8px;
  background: #ffffff;
}

.topbar {
  display: flex;
  justify-content: space-between;
  align-items: center;
  padding: 24rpx;
}

.eyebrow,
.title,
.summary-title,
.summary-meta,
.share,
.step-time,
.step-title,
.step-desc,
.step-meta,
.panel-title,
.line,
.trace,
.idempotency {
  display: block;
}

.eyebrow {
  color: #7b8794;
  font-size: 22rpx;
}

.title {
  color: #1f2933;
  font-size: 42rpx;
  font-weight: 750;
  margin-top: 6rpx;
}

.status-pill {
  background: #eef2f7;
  color: #52606d;
  border-radius: 999px;
  padding: 10rpx 18rpx;
  font-size: 24rpx;
}

.status-pill.active {
  background: #e0f2ef;
  color: #116b5a;
}

.composer {
  margin-top: 18rpx;
  padding: 20rpx;
}

.scenario-row,
.action-row,
.tag-row {
  display: flex;
  gap: 14rpx;
  flex-wrap: wrap;
}

.preset,
.primary,
.secondary {
  margin: 0;
  height: 76rpx;
  line-height: 76rpx;
  font-size: 28rpx;
}

.preset {
  background: #f3f6f8;
  color: #334e68;
  border: 1px solid #d9e2ec;
}

.preset.selected {
  background: #e0f2ef;
  color: #116b5a;
  border-color: #7bc9bd;
}

.goal-input {
  width: 100%;
  min-height: 170rpx;
  margin-top: 18rpx;
  padding: 18rpx;
  box-sizing: border-box;
  border: 1px solid #ccd6dd;
  border-radius: 8px;
  background: #fbfcfd;
  font-size: 30rpx;
  line-height: 1.5;
}

.action-row {
  margin-top: 18rpx;
}

.primary {
  flex: 1;
  background: #176b5d;
  color: white;
}

.secondary {
  flex: 1;
  background: #2f4858;
  color: white;
}

.summary,
.section,
.two-col,
.execution-panel,
.notice {
  margin-top: 18rpx;
}

.summary,
.panel {
  padding: 22rpx;
}

.summary-title {
  font-size: 34rpx;
  font-weight: 750;
}

.summary-meta,
.step-time,
.step-meta,
.idempotency {
  color: #627d98;
  font-size: 24rpx;
  margin-top: 8rpx;
}

.share {
  color: #243b53;
  font-size: 28rpx;
  line-height: 1.55;
  margin-top: 16rpx;
}

.step-card {
  display: flex;
  gap: 18rpx;
  padding: 20rpx;
  margin-bottom: 14rpx;
}

.step-index {
  width: 48rpx;
  height: 48rpx;
  line-height: 48rpx;
  border-radius: 999px;
  text-align: center;
  background: #f3c969;
  color: #1f2933;
  font-weight: 750;
  flex-shrink: 0;
}

.step-body {
  flex: 1;
  min-width: 0;
}

.step-title {
  font-size: 30rpx;
  font-weight: 700;
  margin-top: 6rpx;
}

.step-desc {
  color: #334e68;
  font-size: 27rpx;
  line-height: 1.5;
  margin-top: 10rpx;
}

.tag {
  margin-top: 12rpx;
  padding: 8rpx 14rpx;
  border-radius: 999px;
  background: #eef2f7;
  color: #334e68;
  font-size: 23rpx;
}

.panel-title {
  font-size: 30rpx;
  font-weight: 740;
  margin-bottom: 12rpx;
}

.line,
.trace {
  color: #334e68;
  font-size: 26rpx;
  line-height: 1.6;
}

.trace-list {
  max-height: 300rpx;
}

.notice {
  padding: 18rpx;
  border-radius: 8px;
  font-size: 26rpx;
}

.notice.error {
  color: #9b2c2c;
  background: #fff5f5;
  border: 1px solid #fed7d7;
}

@media screen and (min-width: 760px) {
  .page {
    max-width: 980px;
    margin: 0 auto;
  }

  .two-col {
    display: grid;
    grid-template-columns: 1fr 1fr;
    gap: 18rpx;
  }
}
</style>

