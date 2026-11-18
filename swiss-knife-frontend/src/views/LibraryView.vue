<script setup lang="ts">
/** 灵感中心的页面布局；查询、覆盖确认与草稿套用由功能模块统一协调。 */
import { IconSparkles } from '@tabler/icons-vue'
import { useLibraryPage } from '../features/library/useLibraryPage'
import CatalogBrowser from '../features/library/components/CatalogBrowser.vue'
import AssetsPanel from '../features/library/components/AssetsPanel.vue'
import RecipesPanel from '../features/library/components/RecipesPanel.vue'
import LibraryDialog from '../features/library/components/LibraryDialog.vue'
const { studio, session, ready, tabs, view, busy, error, pending, fail, apply, select } =
  useLibraryPage()
</script>
<template>
  <section class="library-page page-section" aria-labelledby="library-title">
    <h1 id="library-title" class="sr-only">灵感素材</h1>
    <nav class="library-view-tabs" aria-label="灵感素材功能">
      <RouterLink
        v-for="item in tabs"
        :key="item.id"
        :to="{ name: 'library', query: item.id === 'discover' ? {} : { view: item.id } }"
        :aria-current="view === item.id ? 'page' : undefined"
        >{{ item.name }}</RouterLink
      >
    </nav>
    <div v-if="!ready" class="page-state" role="status">正在读取你的空间…</div>
    <div v-else-if="!session.user" class="page-state">
      <IconSparkles />
      <p>登录后浏览灵感、收藏模板并保存个人素材。</p>
      <button class="button primary" type="button" @click="studio.requireAccount">
        登录后继续
      </button>
    </div>
    <template v-else
      ><p v-if="error" class="inline-message error" role="alert">{{ error }}</p>
      <AssetsPanel
        v-if="view === 'assets'"
        :key="session.user.username"
        :busy="busy"
        @select="select($event)"
        @failed="fail" /><RecipesPanel
        v-else-if="view === 'recipes'"
        :key="session.user.username"
        :busy="busy"
        @apply="select($event)"
        @failed="fail" /><CatalogBrowser
        v-else
        :key="session.user.username + view"
        :favorites="view === 'favorites'"
        :busy="busy"
        @apply="apply"
        @failed="fail" /></template
    ><LibraryDialog
      v-if="pending && session.user"
      title="替换当前创作内容？"
      :busy="busy"
      @close="pending = null"
      ><div class="library-replace-confirm">
        <p>套用配方会替换工作台里的提示词、设置和参考图。</p>
        <p v-if="error" class="inline-message error" role="alert">{{ error }}</p>
      </div>
      <template #footer>
        <div class="library-replace-actions">
          <button class="button secondary" type="button" :disabled="busy" @click="pending = null">
            取消</button
          ><button
            class="button primary"
            type="button"
            :disabled="busy"
            @click="select(pending!, true)"
          >
            {{ busy ? '正在应用…' : '确认替换并使用' }}
          </button>
        </div>
      </template></LibraryDialog
    >
  </section>
</template>
<style scoped>
.library-page {
  display: grid;
  gap: 24px;
}
.library-view-tabs {
  display: flex;
  gap: 22px;
  flex-wrap: wrap;
  border-bottom: 1px solid var(--line);
}
.library-view-tabs a {
  padding: 0 3px 13px;
  font-size: 13px;
  color: var(--muted);
  border-bottom: 2px solid transparent;
}
.library-view-tabs a[aria-current='page'] {
  color: var(--blue);
  border-bottom-color: var(--blue);
  font-weight: 550;
}
.library-replace-confirm {
  padding: 24px;
}
.library-replace-confirm p {
  color: var(--muted);
  font-size: 13px;
  line-height: 1.8;
}
.library-replace-actions {
  display: flex;
  justify-content: flex-end;
  flex-wrap: wrap;
  gap: 10px;
}
@media (max-width: 540px) {
  .library-page {
    gap: 18px;
  }
  .library-view-tabs {
    gap: 16px;
  }
  .library-view-tabs a {
    font-size: 12px;
  }
}
</style>
