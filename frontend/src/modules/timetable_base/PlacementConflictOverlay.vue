<template>
  <!-- Fenêtre de conflit au dépôt (spec.md, « Déposer un cours sur un créneau occupé ») : couche du
       module, ouverte par le comportement du code d'erreur `PLACEMENT_CONFLICT`
       (timetable.ts::openPlacementConflict), que le refus vienne de la grille, de la Fiche T ou du
       formulaire générique d'un cours (audit d'architecture SEP-6 point 4). -->
  <PlacementConflictDialog
    :conflict="pendingConflict"
    :courses="courses"
    :timeslots="timeslots"
    :canReplace="placementAvailable()"
    @cancel="cancelConflict"
    @swap="resolveConflictBySwap"
    @displace="resolveConflictByDisplacing"
  />
</template>

<script setup lang="ts">
import { defineAsyncComponent } from 'vue';
import {
  courses, timeslots, pendingConflict, cancelConflict, resolveConflictBySwap, resolveConflictByDisplacing,
  placementAvailable,
} from './timetable';

const PlacementConflictDialog = defineAsyncComponent(() => import('./components/PlacementConflictDialog.vue'));
</script>
