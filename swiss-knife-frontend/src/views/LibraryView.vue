<script setup lang="ts">
import { useErrorToast } from '../shared/useErrorToast'

/** 灵感中心的页面布局；查询、覆盖确认与草稿套用由功能模块统一协调。 */
import { IconSparkles } from '@tabler/icons-vue'
import { useLibraryPage } from '../features/library/useLibraryPage'
import CatalogBrowser from '../features/library/components/CatalogBrowser.vue'
import AssetsPanel from '../features/library/components/AssetsPanel.vue'
import RecipesPanel from '../features/library/components/RecipesPanel.vue'
import LibraryDialog from '../features/library/components/LibraryDialog.vue'
const { studio, session, ready, tabs, view, busy, error, pending, fail, apply, select } =
  useLibraryPage()

useErrorToast(error)
</script>
<template>
  <section class="library-page page-section" aria-labelledby="library-title">
    <h1 class="sr-only" id="library-title">灵感素材</h1>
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
    <template v-else>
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
  gap: 28px;
  min-width: 0;
  padding-top: 32px;
}
.library-page-heading {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 24px;
}
.library-page-heading h1 {
  margin: 0;
  font-size: clamp(26px, 2.5vw, 30px);
  font-weight: 650;
  letter-spacing: -0.045em;
  line-height: 1.3;
}
.library-page-heading p {
  margin: 10px 0 0;
  color: var(--muted);
  font-size: 14px;
  line-height: 1.7;
}
.library-page-heading > a {
  flex: none;
}
.library-view-tabs {
  display: flex;
  gap: 28px;
  overflow-x: auto;
  border-bottom: 1px solid var(--line);
}
.library-view-tabs a {
  flex: none;
  padding: 0 0 15px;
  font-size: 14px;
  color: var(--muted);
  border-bottom: 2px solid transparent;
}
.library-view-tabs a[aria-current='page'] {
  color: var(--ink);
  border-bottom-color: var(--ink);
  font-weight: 600;
}
.library-view-tabs a:focus-visible {
  outline: 2px solid var(--focus-ring);
  outline-offset: -2px;
}
.library-replace-confirm {
  padding: 24px;
}
.library-replace-confirm p {
  color: var(--muted);
  font-size: 14px;
  line-height: 1.8;
}
.library-replace-actions {
  display: flex;
  justify-content: flex-end;
  flex-wrap: wrap;
  gap: 10px;
}
@media (max-width: 600px) {
  .library-page {
    gap: 22px;
    padding-top: 22px;
  }
  .library-page-heading {
    align-items: flex-start;
    gap: 14px;
  }
  .library-page-heading > a {
    padding-inline: 10px;
    font-size: 12px;
  }
  .library-view-tabs {
    gap: 22px;
  }
  .library-view-tabs a {
    font-size: 13px;
  }
}
</style>
