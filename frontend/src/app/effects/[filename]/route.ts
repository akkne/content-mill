import { editingArtwork } from "@/lib/editing-artwork";

export async function GET(_request: Request, { params }: { params: Promise<{ filename: string }> }) {
  return editingArtwork("effects", (await params).filename);
}
