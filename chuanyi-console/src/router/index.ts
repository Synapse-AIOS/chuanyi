/**
 * Vue Router 4 配置
 *
 * 路由按 docs/v3/frontend.md §4 定义。Phase 1.2 起逐步填充各 view。
 */
import { createRouter, createWebHistory, type RouteRecordRaw } from "vue-router";

const routes: RouteRecordRaw[] = [
  {
    path: "/login",
    name: "login",
    component: () => import("@/views/LoginView.vue"),
    meta: { public: true, title: "登录" },
  },
  {
    path: "/",
    component: () => import("@/views/MainLayout.vue"),
    redirect: "/dashboard",
    children: [
      {
        path: "dashboard",
        name: "dashboard",
        component: () => import("@/views/DashboardView.vue"),
        meta: { title: "仪表盘" },
      },
      {
        path: "apps",
        name: "apps-list",
        component: () => import("@/views/AppsListView.vue"),
        meta: { title: "App 管理" },
      },
      {
        path: "apps/:name",
        name: "app-detail",
        component: () => import("@/views/AppDetailView.vue"),
        meta: { title: "App 详情" },
      },
      {
        path: "setup",
        name: "setup",
        component: () => import("@/views/SetupWizardView.vue"),
        meta: { title: "模型配置向导" },
      },
      {
        path: "playground",
        name: "playground",
        component: () => import("@/views/PlaygroundView.vue"),
        meta: { title: "Playground" },
      },
      {
        path: "logs",
        name: "logs",
        component: () => import("@/views/LogsView.vue"),
        meta: { title: "调用日志" },
      },
      {
        path: "insights",
        name: "insights",
        component: () => import("@/views/InsightsView.vue"),
        meta: { title: "Insights" },
      },
      {
        path: "advisor",
        name: "advisor",
        component: () => import("@/views/AdvisorView.vue"),
        meta: { title: "Advisor" },
      },
      {
        path: "scripts",
        name: "scripts",
        component: () => import("@/views/ScriptsView.vue"),
        meta: { title: "Python 脚本" },
      },
      // Phase 3: 调用日志 + 自定义脚本
      // Phase 5: Insights
      // Phase 6: Advisor
    ],
  },
  {
    // 兜底
    path: "/:pathMatch(.*)*",
    name: "not-found",
    component: () => import("@/views/NotFoundView.vue"),
    meta: { public: true, title: "页面不存在" },
  },
];

const router = createRouter({
  history: createWebHistory(),
  routes,
});

router.beforeEach((to) => {
  // 设置标题
  if (typeof to.meta.title === "string") {
    document.title = `${to.meta.title} · ChuanYi Console`;
  }

  // TODO Phase 1.2: 登录守卫
  // if (!to.meta.public && !useAuthStore().isAuthenticated) {
  //   return { name: "login", query: { redirect: to.fullPath } };
  // }
});

export default router;
