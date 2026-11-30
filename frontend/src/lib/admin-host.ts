export function isAdminHost(host: string | null) {
  const hostname = host?.toLowerCase().replace(/:\d+$/, "");
  return (
    hostname ===
    (process.env.MILL_ADMIN_HOST || "admin.mill-content.ru").toLowerCase()
  );
}
