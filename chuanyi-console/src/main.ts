/**
 * ChuanYi Console - 应用入口
 *
 * 详见 docs/v3/frontend.md 与 docs/v4/06-Chat-UI-SDK.md。
 */
import { createApp } from "vue";
import { createPinia } from "pinia";

import App from "./App.vue";
import router from "./router";
import "./styles/main.scss";

const app = createApp(App);

app.use(createPinia());
app.use(router);

app.mount("#app");
