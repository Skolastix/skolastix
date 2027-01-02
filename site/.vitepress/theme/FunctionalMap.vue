<script setup lang="ts">
/**
 * Functional map of a school's information system, in eight domains (news of release 0.1.0).
 * <FunctionalMap /> draws the neutral map; <FunctionalMap overlay /> draws the same map with what
 * Skolastix covers: available, experimental, planned, not planned for now. One data set for both
 * maps and both languages: update the statuses here when a module ships (specs/roadmap.md).
 */
import { computed } from 'vue'
import { useData } from 'vitepress'

type Status = 'ok' | 'xp' | 'next' | 'out'
interface Item { fr: string; en: string; status: Status }
interface Domain { fr: string; en: string; items: Item[] }

const props = defineProps<{ overlay?: boolean }>()
const { lang } = useData()
const french = computed(() => lang.value.startsWith('fr'))
const t = (entry: { fr: string; en: string }): string => (french.value ? entry.fr : entry.en)

// First row: the yearly cycle, in order. Second row: what surrounds it.
const DOMAINS: Domain[] = [
  { fr: "Référentiels de l'établissement", en: 'School reference data', items: [
    { fr: 'Établissements, classes, groupes, élèves', en: 'Schools, classes, groups, students', status: 'ok' },
    { fr: 'Enseignants, personnels, salles, matériels', en: 'Teachers, staff, rooms, equipment', status: 'ok' },
    { fr: 'Calendrier, grille horaire, semaines A et B', en: 'Calendar, time grid, A/B weeks', status: 'ok' },
  ] },
  { fr: 'Préparation de la rentrée', en: 'Preparing the school year', items: [
    { fr: 'MEF et services', en: 'Study tracks and services', status: 'ok' },
    { fr: 'TRMD et dotation', en: 'Resource allocation (TRMD)', status: 'ok' },
    { fr: 'Élèves dans les classes et les groupes', en: 'Students in classes and groups', status: 'ok' },
    { fr: 'Affectation des professeurs', en: 'Teacher assignment', status: 'ok' },
  ] },
  { fr: 'Emploi du temps annuel', en: 'Yearly timetable', items: [
    { fr: 'Vœux et contraintes', en: 'Wishes and constraints', status: 'ok' },
    { fr: 'Placement des cours et des salles', en: 'Placing courses and rooms', status: 'ok' },
    { fr: 'Retouches et contrôle de la qualité', en: 'Adjustments and quality checks', status: 'ok' },
    { fr: 'Consultation et impression', en: 'Viewing and printing', status: 'ok' },
  ] },
  { fr: 'Emploi du temps au quotidien', en: 'Day-to-day timetable', items: [
    { fr: 'Remplacements et absences des personnels', en: 'Substitutions and staff absences', status: 'next' },
    { fr: 'Changements de salle, permanences', en: 'Room changes, study periods', status: 'next' },
  ] },
  { fr: 'Échanges avec le ministère', en: 'Exchanges with the ministry', items: [
    { fr: 'STS-web : import et remontée', en: 'STS-web: import and upload', status: 'xp' },
    { fr: 'SIECLE : élèves et groupes', en: 'SIECLE: students and groups', status: 'xp' },
  ] },
  { fr: 'Vie scolaire et évaluation', en: 'School life and assessment', items: [
    { fr: 'Absences et retards des élèves', en: 'Student absences and lateness', status: 'next' },
    { fr: 'Conseils de classe', en: 'Class councils', status: 'next' },
    { fr: 'Notes et bulletins', en: 'Grades and report cards', status: 'out' },
  ] },
  { fr: 'Relations avec les familles', en: 'Relations with families', items: [
    { fr: 'Rencontres parents-professeurs', en: 'Parent-teacher meetings', status: 'next' },
    { fr: 'Publication et notifications', en: 'Publishing and notifications', status: 'next' },
  ] },
  { fr: "Administration de l'outil", en: 'Administration', items: [
    { fr: 'Comptes, droits, connexion fédérée', en: 'Accounts, rights, federated sign-in', status: 'ok' },
    { fr: 'Plusieurs établissements par serveur', en: 'Several schools per server', status: 'ok' },
  ] },
]

const LEGEND: { status: Status; fr: string; en: string }[] = [
  { status: 'ok', fr: 'Disponible', en: 'Available' },
  { status: 'xp', fr: 'Expérimental', en: 'Experimental' },
  { status: 'next', fr: 'Prévu', en: 'Planned' },
  { status: 'out', fr: "Pas prévu pour l'instant", en: 'Not planned for now' },
]

const ariaLabel = computed(() => {
  if (french.value) return props.overlay ? 'Carte fonctionnelle, avec ce que couvre Skolastix' : "Carte fonctionnelle du système d'information d'un établissement"
  return props.overlay ? 'Functional map, with what Skolastix covers' : "Functional map of a school's information system"
})
</script>

<template>
  <figure class="fmap" :class="{ overlay: props.overlay }" :aria-label="ariaLabel">
    <div class="fmap-grid">
      <section v-for="(domain, i) in DOMAINS" :key="domain.en" class="fmap-domain" :class="{ cycle: i < 4 }">
        <h3>{{ t(domain) }}</h3>
        <ul>
          <li v-for="item in domain.items" :key="item.en" :class="props.overlay ? `is-${item.status}` : ''">
            {{ t(item) }}<span v-if="props.overlay" class="visually-hidden"> — {{ t(LEGEND.find((l) => l.status === item.status)!) }}</span>
          </li>
        </ul>
      </section>
    </div>
    <figcaption v-if="props.overlay" class="fmap-legend">
      <span v-for="entry in LEGEND" :key="entry.status" :class="`is-${entry.status}`">{{ t(entry) }}</span>
    </figcaption>
  </figure>
</template>

<style scoped>
.fmap {
  margin: 1.5rem 0 2rem;
}
.fmap-grid {
  display: grid;
  grid-template-columns: repeat(4, 1fr);
  gap: 18px 22px;
}
.fmap-domain {
  position: relative;
  border: 1px solid var(--vp-c-divider);
  border-radius: 12px;
  padding: 12px 12px 14px;
  background: var(--vp-c-bg-soft);
}
/* The first row is the yearly cycle: an arrow links each domain to the next one. */
.fmap-domain.cycle:not(:nth-child(4))::after {
  content: '→';
  position: absolute;
  right: -18px;
  top: 14px;
  font-size: 15px;
  color: var(--vp-c-text-3);
}
.fmap-domain h3 {
  margin: 0 0 10px;
  padding: 0;
  border: 0;
  font-size: 14px;
  line-height: 1.3;
  font-weight: 700;
  color: var(--vp-c-text-1);
}
.fmap-domain ul {
  list-style: none;
  margin: 0;
  padding: 0;
  display: flex;
  flex-direction: column;
  gap: 6px;
}
.fmap-domain li {
  margin: 0;
  padding: 6px 9px;
  border-radius: 7px;
  border: 1px solid var(--vp-c-divider);
  background: var(--vp-c-bg);
  font-size: 13px;
  line-height: 1.35;
  color: var(--vp-c-text-2);
}
/* Overlay: the same items, coloured by status (colours of the application, tokens.css). */
.is-ok {
  background: #0f766e !important;
  border-color: #115e59 !important;
  color: #fff !important;
}
.is-xp {
  background: #fffbeb !important;
  border-color: #b45309 !important;
  color: #b45309 !important;
}
.is-next {
  border-style: dashed !important;
  color: var(--vp-c-text-1) !important;
}
.is-out {
  background: transparent !important;
  color: var(--vp-c-text-3) !important;
  border-style: dotted !important;
}
.fmap-legend {
  display: flex;
  flex-wrap: wrap;
  gap: 10px;
  margin-top: 16px;
  font-size: 13px;
}
.fmap-legend span {
  padding: 4px 10px;
  border-radius: 999px;
  border: 1px solid var(--vp-c-divider);
  background: var(--vp-c-bg);
  color: var(--vp-c-text-2);
}
.visually-hidden {
  position: absolute;
  width: 1px;
  height: 1px;
  overflow: hidden;
  clip: rect(0 0 0 0);
  white-space: nowrap;
}
@media (max-width: 860px) {
  .fmap-grid {
    grid-template-columns: repeat(2, 1fr);
  }
  .fmap-domain.cycle::after {
    display: none;
  }
}
</style>
