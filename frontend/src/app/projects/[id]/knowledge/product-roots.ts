type Folder = { id: string; parent_id: string | null; name: string };

export function productRoots<T extends Folder>(folders: T[]) {
  const brand = folders.find(item => !item.parent_id && item.name === "Бренд");
  return folders.filter(item => item.parent_id === brand?.id && ["Товары", "Продукты"].includes(item.name));
}
