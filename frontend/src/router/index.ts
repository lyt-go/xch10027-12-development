import { createRouter, createWebHistory } from 'vue-router'

import Overview from '@/views/Overview.vue'
import WorkbenchView from '@/views/WorkbenchView.vue'
import JointReviewView from '@/views/JointReviewView.vue'
import ReportDetailView from '@/views/ReportDetailView.vue'

const router = createRouter({
  history: createWebHistory(),
  routes: [
    { path: '/', name: 'overview', component: Overview },
    { path: '/joint-review', name: 'joint-review', component: JointReviewView },
    { path: '/assessment_report/:id', name: 'report-detail', component: ReportDetailView, props: true },
    { path: '/:moduleKey', name: 'module', component: WorkbenchView, props: true },
  ],
})

export default router
