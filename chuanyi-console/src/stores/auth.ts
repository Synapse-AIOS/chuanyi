/**
 * 登录状态 Store
 * Phase 1.2 实现
 */
import { defineStore } from "pinia";
import { ref } from "vue";

export const useAuthStore = defineStore("auth", () => {
  const isAuthenticated = ref(false);
  const username = ref<string | null>(null);

  function login(_username: string, _password: string) {
    // Phase 1.2 实现
  }

  function logout() {
    isAuthenticated.value = false;
    username.value = null;
  }

  return { isAuthenticated, username, login, logout };
});
