/** 素材领域的同源 API 客户端；仅负责序列化，不保存账号或界面状态。 */
import { api } from '../../shared/http.ts'
import type {
  AssetKind,
  AssetPage,
  LibraryAsset,
  LibraryPage,
  LibraryRecipe,
  RecipePage,
  RecipeInput,
  LibraryItem,
} from './types.ts'

export const libraryService = {
  recommendations: () => api<{ items: LibraryItem[] }>('library/recommendations/?limit=6'),
  /** 只传条目身份和参考图序号，下载地址与图片验证均由服务端决定。 */
  reference: (id: string, index: number) =>
    api<Blob>(`library/items/${encodeURIComponent(id)}/references/${index}/`, {}, 'image'),
  items(query: {
    q?: string
    category?: string
    favorites?: boolean
    page?: number
    source?: string
  }) {
    const params = new URLSearchParams({ page: String(query.page || 1) })
    if (query.q) params.set('q', query.q)
    if (query.category) params.set('category', query.category)
    if (query.favorites) params.set('favorites', 'true')
    if (query.source) params.set('source', query.source)
    return api<LibraryPage>(`library/items/?${params}`)
  },
  favorite(id: string, selected: boolean) {
    return api(
      `library/items/${encodeURIComponent(id)}/favorite/`,
      selected ? {} : undefined,
      'json',
      selected ? 'PUT' : 'DELETE',
    )
  },
  assets: () => api<AssetPage>('library/assets/'),
  uploadAsset(image: File, name: string, kind: AssetKind) {
    const data = new FormData()
    data.append('image', image)
    data.append('name', name.trim())
    data.append('kind', kind)
    return api<LibraryAsset>('library/assets/', data)
  },
  deleteAsset: (id: string) =>
    api(`library/assets/${encodeURIComponent(id)}/`, undefined, 'json', 'DELETE'),
  recipes: () => api<RecipePage>('library/recipes/'),
  saveRecipe: (body: RecipeInput) => api<LibraryRecipe>('library/recipes/', body),
  deleteRecipe: (id: string) =>
    api(`library/recipes/${encodeURIComponent(id)}/`, undefined, 'json', 'DELETE'),
}
