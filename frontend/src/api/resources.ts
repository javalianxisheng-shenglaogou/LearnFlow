import http from './http'
import type {
  FavoriteItem,
  FavoriteList,
  FavoritePayload,
  ResourceFeedback,
  ResourceFeedbackResult,
  ResourceMeta,
  ResourceSource,
  UnitResources,
} from '../types'

export function getResourceMeta() {
  return http.get<ResourceMeta>('/resources/meta')
}

export function getUnitResources(
  unitId: number,
  params?: {
    sources?: ResourceSource[]
    refresh?: boolean
    limit?: number
    adaptive?: boolean
  },
) {
  const query: Record<string, string | number | boolean> = {}
  if (params?.sources?.length) query.sources = params.sources.join(',')
  if (params?.refresh) query.refresh = true
  if (params?.limit) query.limit = params.limit
  if (params?.adaptive) query.adaptive = true
  return http.get<UnitResources>(`/units/${unitId}/resources`, { params: query })
}

export function submitResourceFeedback(recommendationId: number, feedback: ResourceFeedback) {
  return http.post<ResourceFeedbackResult>('/resources/feedback', {
    recommendation_id: recommendationId,
    feedback,
  })
}

export function listFavorites(params?: { tag?: string; source_type?: ResourceSource; q?: string }) {
  const query: Record<string, string> = {}
  if (params?.tag) query.tag = params.tag
  if (params?.source_type) query.source_type = params.source_type
  if (params?.q) query.q = params.q
  return http.get<FavoriteList>('/resources/favorites', { params: query })
}

export function saveFavorite(resourceId: number, payload: FavoritePayload) {
  return http.put<FavoriteItem>(`/resources/favorites/${resourceId}`, payload)
}

export function removeFavorite(resourceId: number) {
  return http.delete<void>(`/resources/favorites/${resourceId}`)
}
