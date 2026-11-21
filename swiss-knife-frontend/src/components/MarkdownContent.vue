<script setup lang="ts">
/**
 * 只读 Markdown 渲染器。
 * 禁止原始HTML和远程图片，提示词只作为文本格式展示；外链始终隔离新窗口上下文。
 */
import { computed } from 'vue'
import MarkdownIt from 'markdown-it'

const props = defineProps<{ content: string }>()
const markdown = new MarkdownIt({
  html: false,
  breaks: true,
  linkify: false,
  typographer: false,
}).disable('image')
const originalLink = markdown.renderer.rules.link_open
markdown.renderer.rules.link_open = (tokens, index, options, environment, renderer) => {
  tokens[index].attrSet('target', '_blank')
  tokens[index].attrSet('rel', 'noopener noreferrer')
  return originalLink
    ? originalLink(tokens, index, options, environment, renderer)
    : renderer.renderToken(tokens, index, options)
}
const rendered = computed(() => markdown.render(props.content))
</script>

<template>
  <div class="markdown-content" v-html="rendered"></div>
</template>

<style>
.markdown-content {
  min-width: 0;
  overflow-wrap: anywhere;
  color: inherit;
  font-size: 14px;
  line-height: 1.8;
}
.markdown-content > :first-child {
  margin-top: 0;
}
.markdown-content > :last-child {
  margin-bottom: 0;
}
.markdown-content :is(h1, h2, h3, h4, h5, h6) {
  margin: 1.1em 0 0.45em;
  line-height: 1.4;
  font-weight: 700;
}
.markdown-content h1 {
  font-size: 1.55em;
}
.markdown-content h2 {
  font-size: 1.3em;
}
.markdown-content :is(h3, h4, h5, h6) {
  font-size: 1.1em;
}
.markdown-content p {
  margin: 0.65em 0;
  white-space: normal;
}
.markdown-content :is(ul, ol) {
  margin: 0.6em 0;
  padding-left: 1.65em;
}
.markdown-content li + li {
  margin-top: 0.25em;
}
.markdown-content blockquote {
  margin: 0.8em 0;
  padding: 7px 13px;
  border-left: 3px solid var(--accent);
  background: var(--panel);
  color: var(--muted);
}
.markdown-content pre {
  overflow: auto;
  padding: 14px;
  border: 1px solid var(--line);
  border-radius: 9px;
  background: var(--canvas);
}
.markdown-content code {
  font-family: ui-monospace, SFMono-Regular, Consolas, monospace;
  font-size: 0.88em;
  padding: 2px 5px;
  border-radius: 4px;
  background: var(--panel);
}
.markdown-content pre code {
  padding: 0;
  background: transparent;
}
.markdown-content a {
  color: var(--accent);
  text-decoration: underline;
  text-underline-offset: 3px;
}
.markdown-content hr {
  border: 0;
  border-top: 1px solid var(--line);
  margin: 1.2em 0;
}
.markdown-content table {
  display: block;
  width: 100%;
  overflow: auto;
  border-collapse: collapse;
}
.markdown-content th,
.markdown-content td {
  padding: 7px 10px;
  border: 1px solid var(--line);
  text-align: left;
}
.markdown-content th {
  background: var(--panel);
}
</style>
