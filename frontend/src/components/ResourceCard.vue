<script setup lang="ts">
import { computed } from 'vue'
import { Clock, Link, MagicStick, Star, StarFilled } from '@element-plus/icons-vue'
import MarkdownView from './MarkdownView.vue'
import {
  DIFFICULTY_LABELS,
  RESOURCE_FEEDBACK_OPTIONS,
  RESOURCE_SOURCE_LABELS,
  type ResourceFeedback,
  type ResourceItem,
} from '../types'

const props = defineProps<{
  item: ResourceItem
  busy?: boolean
  favoriteBusy?: boolean
}>()
const emit = defineEmits<{
  (e: 'feedback', payload: { recommendationId: number; feedback: ResourceFeedback }): void
  (e: 'favorite', payload: { resourceId: number; favorited: boolean }): void
}>()

const sourceLabel = computed(
  () => RESOURCE_SOURCE_LABELS[props.item.source_type] ?? props.item.source_type,
)
const sourceTagType = computed<'primary' | 'success' | 'warning'>(() => {
  if (props.item.source_type === 'curated') return 'success'
  if (props.item.source_type === 'search') return 'primary'
  return 'warning'
})
const sourceIcon = computed(() => {
  if (props.item.source_type === 'search') return Link
  if (props.item.source_type === 'ai') return MagicStick
  return Star
})
const difficultyLabel = computed(
  () => DIFFICULTY_LABELS[props.item.difficulty] ?? props.item.difficulty,
)
const difficultyTagType = computed<'success' | 'warning' | 'danger' | 'info'>(() => {
  if (props.item.difficulty === 'easy') return 'success'
  if (props.item.difficulty === 'hard') return 'danger'
  return 'warning'
})
const isAi = computed(() => props.item.source_type === 'ai')
const isActivedFeedback = (value: Exclude<ResourceFeedback, ''>) =>
  props.item.feedback === value
</script>

<template>
  <article class="resource-card" :class="[`is-${item.source_type}`, { 'is-rated': item.feedback === 'useful' }]">
    <div class="resource-head">
      <div class="resource-tags">
        <el-tag :type="sourceTagType" effect="light" round size="small">
          <el-icon class="tag-icon"><component :is="sourceIcon" /></el-icon>
          {{ sourceLabel }}
        </el-tag>
        <el-tag :type="difficultyTagType" effect="plain" round size="small">
          {{ difficultyLabel }}
        </el-tag>
        <span class="resource-time">
          <el-icon><Clock /></el-icon>{{ item.duration_minutes }} 分钟
        </span>
      </div>
      <div class="resource-head-right">
        <el-tag v-if="item.feedback === 'useful'" type="success" effect="dark" round size="small">
          有用
        </el-tag>
        <el-tag v-else-if="item.feedback" type="info" effect="plain" round size="small">
          已反馈
        </el-tag>
        <el-button
          size="small"
          round
          :type="item.favorited ? 'warning' : 'default'"
          :plain="!item.favorited"
          :icon="item.favorited ? StarFilled : Star"
          :loading="favoriteBusy"
          @click="emit('favorite', { resourceId: item.resource_id, favorited: !item.favorited })"
        >
          {{ item.favorited ? '已收藏' : '收藏' }}
        </el-button>
        <a
          v-if="!isAi && item.url"
          class="resource-link"
          :href="item.url"
          target="_blank"
          rel="noopener noreferrer"
        >
          查看原文
          <el-icon><Link /></el-icon>
        </a>
      </div>
    </div>

    <h3 class="resource-title">{{ item.title }}</h3>
    <p class="resource-reason">{{ item.reason }}</p>

    <div v-if="isAi" class="resource-ai-content">
      <MarkdownView :content="item.summary" />
    </div>
    <p v-else class="resource-summary">{{ item.summary }}</p>

    <div class="resource-footer">
      <div class="resource-tags-list">
        <span v-for="tag in item.tags" :key="tag" class="kp-tag">{{ tag }}</span>
      </div>
      <div class="resource-feedback">
        <span class="resource-feedback-label">这条推荐对你</span>
        <el-button
          v-for="option in RESOURCE_FEEDBACK_OPTIONS"
          :key="option.value"
          size="small"
          round
          :type="isActivedFeedback(option.value) ? 'primary' : 'default'"
          :plain="!isActivedFeedback(option.value)"
          :loading="busy"
          @click="
            emit('feedback', {
              recommendationId: item.recommendation_id,
              feedback: isActivedFeedback(option.value) ? '' : option.value,
            })
          "
        >
          {{ option.label }}
        </el-button>
      </div>
    </div>
  </article>
</template>
