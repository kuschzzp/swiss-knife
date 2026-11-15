import { api } from "../../shared/http";

export function adminApi<T>(
  path: string,
  method: "GET" | "POST" | "PUT" | "DELETE" = "GET",
  body?: object | FormData,
) {
  return api<T>(`admin/${path}`, body, "json", method);
}
