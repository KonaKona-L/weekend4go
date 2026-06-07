const DEFAULT_API_BASE = "http://127.0.0.1:8000";

function apiBase() {
  if (typeof import.meta !== "undefined" && import.meta.env && import.meta.env.VITE_API_BASE_URL) {
    return import.meta.env.VITE_API_BASE_URL;
  }
  return DEFAULT_API_BASE;
}

export function requestJson(path, data) {
  return new Promise((resolve, reject) => {
    uni.request({
      url: `${apiBase()}${path}`,
      method: "POST",
      data,
      header: {
        "Content-Type": "application/json",
      },
      success: (response) => {
        if (response.statusCode >= 200 && response.statusCode < 300) {
          resolve(response.data);
          return;
        }
        reject(new Error(response.data?.detail || `请求失败：${response.statusCode}`));
      },
      fail: (error) => reject(new Error(error.errMsg || "网络请求失败")),
    });
  });
}

export function createPlan(message) {
  return requestJson("/api/plan", { message });
}

export function executePlan(message, recipient) {
  return requestJson("/api/execute", { message, recipient });
}

