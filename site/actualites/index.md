---
title: Actualités
description: Les nouvelles du projet Skolastix.
---

<script setup lang="ts">
import { withBase } from 'vitepress'
import { data as posts } from './posts.data.mts'

function formatDate(isoDate: string): string {
  return new Date(`${isoDate}T12:00:00`).toLocaleDateString('fr-FR', {
    day: 'numeric',
    month: 'long',
    year: 'numeric',
  })
}
</script>

# Actualités

Les nouvelles versions, les annonces et la vie du projet. Pour en discuter :
[le forum](https://skolastix.discourse.group/).

<ul class="news-list">
  <li v-for="post in posts" :key="post.url">
    <span class="news-date">{{ formatDate(post.date) }}</span>
    <h2><a :href="withBase(post.url)">{{ post.title }}</a></h2>
    <p>{{ post.description }}</p>
  </li>
</ul>
