<script setup lang="ts">
import { computed, onMounted, reactive, ref, watch } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { ElMessage } from 'element-plus'
import { Delete, EditPen, Reading, Refresh, Search } from '@element-plus/icons-vue'
import ResourceCard from '../components/ResourceCard.vue'
import {
  getResourceMeta,
  getUnitResources,
  listFavorites,
  removeFavorite,
  saveFavorite,
  submitResourceFeedback,
} from '../api/resources'
import { getErrorMessage } from '../utils/error'
import {
  DIFFICULTY_LABELS,
  RESOURCE_SOURCE_LABELS,
  RESOURCE_SOURCE_OPTIONS,
  UNIT_STATUS_LABELS,
  type FavoriteItem,
  type FavoriteList,
  type ResourceFeedback,
  type ResourceMeta,
  type ResourceSource,
  type UnitResources,
} from '../types'

const route = useRoute()
const router = useRouter()

const meta = ref<ResourceMeta | null>(null)
const metaLoading = ref(true)
const metaError = ref('')

const unitId = ref<number | null>(null)
const selectedSources = ref<ResourceSource[]>(['curated', 'search', 'ai'])
const adaptive = ref(false)
const data = ref<UnitResources | null>(null)
const loading = ref(false)
const refreshing = ref(false)
const loadError = ref('')
const feedbackBusyId = ref<number | null>(null)

const favorites = ref<FavoriteList | null>(null)
const favoritesLoading = ref(false)
const favoritesError = ref('')
const favoriteTag = ref('')
const favoriteBusyId = ref<number | null>(null)
const favoriteEditVisible = ref(false)
const favoriteSaving = ref(false)
const favoriteForm = reactive({
  resource_id: 0,
  title: '',
  tagsText: '',
  note: '',
})

const units = computed(() => meta.value?.units ?? [])
const selectedUnit = computed(() => units.value.find((item) => item.id === unitId.value) ?? null)
const sourceCounts = computed(() => meta.value?.source_counts ?? { curated: 0, search: 0, ai: 0 })
const usefulRate = computed(() => {
  const rated = meta.value?.rated_count ?? 0
  if (!rated) return 0
  return Math.round(((meta.value?.useful_count ?? 0) / rated) * 100)
})

function unitLabel(unit: { title: string; status: string; stage_title: string }): string {
  return `${unit.title} · ${UNIT_STATUS_LABELS[unit.status as keyof typeof UNIT_STATUS_LABELS] ?? unit.status}`
}

async function loadResources(refresh = false, silent = false) {
  if (unitId.value == null) return
  if (!silent) {
    loading.value = true
    loadError.value = ''
  }
  try {
    const { data: result } = await getUnitResources(unitId.value, {
      sources: selectedSources.value,
      refresh,
      limit: 12,
      adaptive: adaptive.value,
    })
    data.value = result
  } catch (error) {
    if (!silent) {
      loadError.value = getErrorMessage(error, '加载资源推荐失败，请稍后重试')
    }
  } finally {
    if (!silent) loading.value = false
  }
}

async function loadMeta() {
  metaLoading.value = true
  metaError.value = ''
  try {
    const { data: result } = await getResourceMeta()
    meta.value = result
    const queryUnit = Number(route.query.unit)
    const fromQuery = result.units.find((item) => item.id === queryUnit)
    if (fromQuery) {
      unitId.value = fromQuery.id
    } else if (unitId.value == null || !result.units.some((item) => item.id === unitId.value)) {
      unitId.value = result.current_unit?.id ?? result.units[0]?.id ?? null
    }
  } catch (error) {
    metaError.value = getErrorMessage(error, '加载资源推荐信息失败，请稍后重试')
  } finally {
    metaLoading.value = false
  }
}

async function handleUnitChange() {
  data.value = null
  if (unitId.value != null) {
    void router.replace({ path: '/resources', query: { unit: String(unitId.value) } })
  }
  await loadResources(false)
}

async function handleRefresh() {
  if (refreshing.value || loading.value) return
  refreshing.value = true
  try {
    await loadResources(true)
    if (data.value?.search_error) {
      ElMessage.warning(`联网搜索暂不可用：${data.value.search_error}`)
    } else if (data.value?.ai_error) {
      ElMessage.warning(`AI 讲解生成失败，已使用本地讲解：${data.value.ai_error}`)
    } else {
      ElMessage.success('已重新生成资源推荐')
    }
  } finally {
    refreshing.value = false
  }
}

async function loadMetaSilent() {
  try {
    const { data: result } = await getResourceMeta()
    meta.value = result
  } catch {
    /* 静默刷新失败不影响当前页面 */
  }
}

async function handleSourceChange() {
  await loadResources(false)
}

async function handleAdaptiveChange() {
  await loadResources(false)
}

async function handleFeedback(payload: { recommendationId: number; feedback: ResourceFeedback }) {
  if (feedbackBusyId.value != null) return
  feedbackBusyId.value = payload.recommendationId
  try {
    const { data: result } = await submitResourceFeedback(
      payload.recommendationId,
      payload.feedback,
    )
    for (const item of data.value?.items ?? []) {
      if (item.recommendation_id === payload.recommendationId) {
        item.feedback = result.feedback
      }
    }
    ElMessage.success(result.feedback ? '已记录你的反馈' : '已取消反馈')
    void loadMetaSilent()
  } catch (error) {
    ElMessage.error(getErrorMessage(error, '提交反馈失败，请稍后重试'))
  } finally {
    feedbackBusyId.value = null
  }
}

async function loadFavorites(silent = false) {
  if (!silent) {
    favoritesLoading.value = true
    favoritesError.value = ''
  }
  try {
    const { data: result } = await listFavorites({ tag: favoriteTag.value || undefined })
    favorites.value = result
  } catch (error) {
    if (!silent) {
      favoritesError.value = getErrorMessage(error, '加载收藏夹失败，请稍后重试')
    }
  } finally {
    if (!silent) favoritesLoading.value = false
  }
}

async function handleFavoriteToggle(payload: { resourceId: number; favorited: boolean }) {
  if (favoriteBusyId.value != null) return
  favoriteBusyId.value = payload.resourceId
  try {
    if (payload.favorited) {
      const item = data.value?.items.find((entry) => entry.resource_id === payload.resourceId)
      await saveFavorite(payload.resourceId, {
        tags: (item?.tags ?? []).slice(0, 5),
        note: '',
      })
      ElMessage.success('已加入收藏夹')
    } else {
      await removeFavorite(payload.resourceId)
      ElMessage.success('已取消收藏')
    }
    for (const entry of data.value?.items ?? []) {
      if (entry.resource_id === payload.resourceId) entry.favorited = payload.favorited
    }
    await loadFavorites(true)
    void loadMetaSilent()
  } catch (error) {
    ElMessage.error(
      getErrorMessage(error, payload.favorited ? '收藏失败，请稍后重试' : '取消收藏失败'),
    )
  } finally {
    favoriteBusyId.value = null
  }
}

function handleFavoriteTagChange(tag: string) {
  favoriteTag.value = favoriteTag.value === tag ? '' : tag
  void loadFavorites()
}

async function handleRemoveFavorite(item: FavoriteItem) {
  if (favoriteBusyId.value != null) return
  favoriteBusyId.value = item.resource_id
  try {
    await removeFavorite(item.resource_id)
    for (const entry of data.value?.items ?? []) {
      if (entry.resource_id === item.resource_id) entry.favorited = false
    }
    ElMessage.success('已取消收藏')
    await loadFavorites(true)
    void loadMetaSilent()
  } catch (error) {
    ElMessage.error(getErrorMessage(error, '取消收藏失败'))
  } finally {
    favoriteBusyId.value = null
  }
}

function openFavoriteEdit(item: FavoriteItem) {
  favoriteForm.resource_id = item.resource_id
  favoriteForm.title = item.title
  favoriteForm.tagsText = item.tags.join('，')
  favoriteForm.note = item.note
  favoriteEditVisible.value = true
}

async function submitFavoriteEdit() {
  if (!favoriteForm.resource_id) return
  const tags = favoriteForm.tagsText
    .split(/[,，、;；\s]+/)
    .map((tag) => tag.trim())
    .filter(Boolean)
  const uniqueTags = Array.from(new Set(tags))
  if (uniqueTags.length > 10) {
    ElMessage.warning('标签最多 10 个')
    return
  }
  favoriteSaving.value = true
  try {
    await saveFavorite(favoriteForm.resource_id, {
      tags: uniqueTags,
      note: favoriteForm.note.trim(),
    })
    favoriteEditVisible.value = false
    ElMessage.success('收藏标签已更新')
    await loadFavorites(true)
  } catch (error) {
    ElMessage.error(getErrorMessage(error, '保存失败，请稍后重试'))
  } finally {
    favoriteSaving.value = false
  }
}

watch(
  () => route.query.unit,
  (value) => {
    const id = Number(value)
    if (id && id !== unitId.value && units.value.some((item) => item.id === id)) {
      unitId.value = id
      void loadResources(false)
    }
  },
)

onMounted(async () => {
  await loadMeta()
  if (unitId.value != null) {
    await loadResources(false)
  }
  void loadFavorites()
})
</script>

<template>
  <div class="page resource-page">
    <section class="hero">
      <h1>资源推荐</h1>
      <p>
        按学习单元匹配精选资源库、联网搜索结果与 AI 讲解，并结合你的水平与反馈排序。
        点击「有用 / 太难 / 太简单」等反馈后，下次推荐会自动调整顺序。
      </p>
      <div class="hero-actions">
        <el-button
          type="primary"
          round
          :icon="Refresh"
          :loading="refreshing"
          :disabled="unitId == null"
          @click="handleRefresh"
        >
          重新生成推荐
        </el-button>
        <el-button round :icon="Reading" @click="router.push('/path')">返回学习路径</el-button>
      </div>
    </section>

    <el-alert
      v-if="metaError"
      class="dash-alert"
      type="error"
      :closable="false"
      show-icon
      :title="metaError"
    />

    <div class="dash-stats resource-stats">
      <div class="dash-stat-card">
        <span class="dash-stat-label">已推荐资源</span>
        <div class="dash-stat-value">{{ meta?.total_recommendations ?? 0 }}<small> 条</small></div>
        <span class="dash-stat-hint">精选 {{ sourceCounts.curated }} · 搜索 {{ sourceCounts.search }} · AI {{ sourceCounts.ai }}</span>
      </div>
      <div class="dash-stat-card">
        <span class="dash-stat-label">已评价</span>
        <div class="dash-stat-value">{{ meta?.rated_count ?? 0 }}<small> 条</small></div>
        <span class="dash-stat-hint">反馈会参与推荐排序</span>
      </div>
      <div class="dash-stat-card">
        <span class="dash-stat-label">有用占比</span>
        <div class="dash-stat-value">{{ usefulRate }}<small> %</small></div>
        <span class="dash-stat-hint">其中 {{ meta?.useful_count ?? 0 }} 条标记为有用</span>
      </div>
      <div class="dash-stat-card">
        <span class="dash-stat-label">可选学习单元</span>
        <div class="dash-stat-value">{{ units.length }}<small> 个</small></div>
        <span class="dash-stat-hint">覆盖当前学习路径的全部单元</span>
      </div>
    </div>

    <section v-if="!metaLoading && !metaError && units.length === 0" class="panel">
      <div class="path-empty">
        <div class="path-empty-icon">
          <el-icon><Reading /></el-icon>
        </div>
        <h2 class="panel-title">还没有可推荐资源的学习单元</h2>
        <p class="panel-desc path-empty-desc">
          资源推荐会围绕你的学习路径单元展开。先到「学习路径」生成路径，再回来查看为每个单元挑选的精选资源、搜索结果与 AI 讲解。
        </p>
        <el-button type="primary" round @click="router.push('/path')">去生成学习路径</el-button>
      </div>
    </section>

    <template v-else>
      <section class="panel resource-config-panel">
        <div class="panel-head">
          <div>
            <h2 class="panel-title">推荐设置</h2>
            <p class="panel-desc">
              选择学习单元与资源来源；同一单元再次打开会复用已生成的推荐，不会重复调用
            </p>
          </div>
          <el-button size="small" round :icon="Refresh" :loading="metaLoading" @click="loadMeta">
            刷新单元
          </el-button>
        </div>

        <div class="resource-form">
          <div class="exercise-field">
            <label class="exercise-field-label">学习单元</label>
            <el-select
              v-model="unitId"
              placeholder="选择学习单元"
              :loading="metaLoading"
              @change="handleUnitChange"
            >
              <el-option
                v-for="unit in units"
                :key="unit.id"
                :value="unit.id"
                :label="unitLabel(unit)"
              >
                <div class="resource-unit-option">
                  <span class="resource-unit-title">{{ unit.title }}</span>
                  <span class="resource-unit-meta">{{ unit.stage_title }} · {{ UNIT_STATUS_LABELS[unit.status] }}</span>
                </div>
              </el-option>
            </el-select>
          </div>
          <div class="exercise-field">
            <label class="exercise-field-label">资源来源</label>
            <el-checkbox-group v-model="selectedSources" @change="handleSourceChange">
              <el-checkbox
                v-for="option in RESOURCE_SOURCE_OPTIONS"
                :key="option.value"
                :value="option.value"
              >
                {{ option.label }}
              </el-checkbox>
            </el-checkbox-group>
          </div>
          <div class="exercise-field">
            <label class="exercise-field-label">推荐方式</label>
            <div class="resource-adaptive-switch">
              <el-switch v-model="adaptive" @change="handleAdaptiveChange" />
              <span>按掌握度优先推荐资源</span>
            </div>
          </div>
        </div>

        <div v-if="selectedUnit" class="resource-unit-info">
          <span class="kp-tag">{{ selectedUnit.stage_title }}</span>
          <el-tag effect="plain" round size="small">
            {{ UNIT_STATUS_LABELS[selectedUnit.status] }}
          </el-tag>
          <span v-for="kp in selectedUnit.knowledge_points" :key="kp" class="kp-tag">{{ kp }}</span>
        </div>
      </section>

      <el-alert
        v-if="loadError"
        class="dash-alert"
        type="error"
        :closable="false"
        show-icon
        :title="loadError"
      />

      <template v-if="data">
        <el-alert
          v-if="adaptive && data.adaptive_note"
          class="dash-alert"
          type="info"
          :closable="false"
          show-icon
          :title="`已开启按掌握度推荐：${data.adaptive_note}`"
        />
        <el-alert
          v-if="data.search_error"
          class="dash-alert"
          type="warning"
          :closable="false"
          show-icon
          title="联网搜索暂不可用，已跳过联网结果"
        />
        <el-alert
          v-if="data.ai_error"
          class="dash-alert"
          type="warning"
          :closable="false"
          show-icon
          title="AI 讲解生成失败，已显示本地模板讲解"
        />

        <section class="panel">
          <div class="panel-head">
            <div>
              <h2 class="panel-title">
                为「{{ data.unit.title }}」推荐的资源
              </h2>
              <p class="panel-desc">
                共 {{ data.total }} 条 ·
                {{
                  data.sources.map((source) => RESOURCE_SOURCE_LABELS[source]).join('、')
                }}
                <template v-if="data.search_cached"> · 搜索命中缓存</template>
              </p>
            </div>
            <span v-if="loading" class="panel-loading">加载中…</span>
            <el-button
              v-else
              size="small"
              round
              :icon="Refresh"
              :loading="refreshing"
              @click="handleRefresh"
            >
              刷新推荐
            </el-button>
          </div>

          <div v-if="data.items.length === 0" class="empty-state">
            <div class="path-empty-icon">
              <el-icon><Search /></el-icon>
            </div>
            <p>当前筛选条件下没有推荐结果，试试勾选更多来源或点击「刷新推荐」重新生成。</p>
          </div>
          <div v-else class="resource-list">
            <ResourceCard
              v-for="item in data.items"
              :key="item.recommendation_id"
              :item="item"
              :busy="feedbackBusyId === item.recommendation_id"
              :favorite-busy="favoriteBusyId === item.resource_id"
              @feedback="handleFeedback"
              @favorite="handleFavoriteToggle"
            />
          </div>
        </section>
      </template>

      <section v-else-if="!loadError" class="panel">
        <div class="empty-state">
          {{ loading ? '正在生成资源推荐…' : '选择学习单元后，这里会显示精选资源、搜索结果与 AI 讲解。' }}
        </div>
      </section>

      <section class="panel favorites-panel">
        <div class="panel-head">
          <div>
            <h2 class="panel-title">我的收藏</h2>
            <p class="panel-desc">
              共 {{ favorites?.total ?? 0 }} 条 · 按标签筛选，点击「编辑标签」可管理收藏标签与备注
            </p>
          </div>
          <el-button
            size="small"
            round
            :icon="Refresh"
            :loading="favoritesLoading"
            @click="loadFavorites()"
          >
            刷新收藏
          </el-button>
        </div>

        <div v-if="favorites && favorites.tags.length" class="favorite-tags">
          <button
            type="button"
            class="favorite-tag-chip"
            :class="{ 'is-active': favoriteTag === '' }"
            @click="handleFavoriteTagChange('')"
          >
            全部
          </button>
          <button
            v-for="tag in favorites.tags"
            :key="tag"
            type="button"
            class="favorite-tag-chip"
            :class="{ 'is-active': favoriteTag === tag }"
            @click="handleFavoriteTagChange(tag)"
          >
            {{ tag }}
          </button>
        </div>

        <el-alert
          v-if="favoritesError"
          type="error"
          :closable="false"
          show-icon
          :title="favoritesError"
          class="dash-alert"
        />

        <div v-if="favoritesLoading && !favorites" class="empty-state">正在加载收藏夹…</div>
        <div v-else-if="!favoritesError && (!favorites || favorites.items.length === 0)" class="empty-state">
          {{
            favoriteTag
              ? `没有带「${favoriteTag}」标签的收藏，换个标签试试。`
              : '还没有收藏资源，在上方推荐列表中点击「收藏」即可加入收藏夹。'
          }}
        </div>
        <div v-else-if="favorites" class="favorite-list">
          <article v-for="item in favorites.items" :key="item.resource_id" class="favorite-item">
            <div class="favorite-item-head">
              <div class="favorite-item-title-row">
                <el-tag
                  :type="
                    item.source_type === 'curated'
                      ? 'success'
                      : item.source_type === 'search'
                        ? 'primary'
                        : 'warning'
                  "
                  effect="light"
                  round
                  size="small"
                >
                  {{ RESOURCE_SOURCE_LABELS[item.source_type] }}
                </el-tag>
                <el-tag effect="plain" round size="small">
                  {{ DIFFICULTY_LABELS[item.difficulty] ?? item.difficulty }}
                </el-tag>
                <span class="resource-time">{{ item.duration_minutes }} 分钟</span>
              </div>
              <div class="favorite-item-actions">
                <el-button size="small" link :icon="EditPen" @click="openFavoriteEdit(item)">
                  编辑标签
                </el-button>
                <el-button
                  size="small"
                  link
                  type="danger"
                  :icon="Delete"
                  :loading="favoriteBusyId === item.resource_id"
                  @click="handleRemoveFavorite(item)"
                >
                  取消收藏
                </el-button>
              </div>
            </div>
            <a
              v-if="item.url"
              class="favorite-item-title"
              :href="item.url"
              target="_blank"
              rel="noopener noreferrer"
            >
              {{ item.title }}
            </a>
            <div v-else class="favorite-item-title">{{ item.title }}</div>
            <p class="favorite-item-summary">{{ item.summary }}</p>
            <div class="favorite-item-tags">
              <span v-for="tag in item.tags" :key="`fav-${tag}`" class="kp-tag is-favorite">
                收藏：{{ tag }}
              </span>
              <span v-for="tag in item.resource_tags" :key="`res-${tag}`" class="kp-tag">
                {{ tag }}
              </span>
            </div>
            <p v-if="item.note" class="favorite-item-note">备注：{{ item.note }}</p>
          </article>
        </div>
      </section>
    </template>

    <el-dialog v-model="favoriteEditVisible" title="编辑收藏标签" width="480px">
      <el-form label-position="top">
        <el-form-item label="资源">
          <div class="favorite-edit-title">{{ favoriteForm.title }}</div>
        </el-form-item>
        <el-form-item label="标签（用逗号或空格分隔，最多 10 个）">
          <el-input
            v-model="favoriteForm.tagsText"
            maxlength="120"
            placeholder="例如：重点，入门，复习"
          />
        </el-form-item>
        <el-form-item label="备注（可选）">
          <el-input
            v-model="favoriteForm.note"
            type="textarea"
            :rows="3"
            maxlength="200"
            show-word-limit
            placeholder="为什么收藏它，或者打算什么时候看"
          />
        </el-form-item>
      </el-form>
      <template #footer>
        <el-button @click="favoriteEditVisible = false">取消</el-button>
        <el-button type="primary" :loading="favoriteSaving" @click="submitFavoriteEdit">
          保存
        </el-button>
      </template>
    </el-dialog>
  </div>
</template>
