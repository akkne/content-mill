import { presetPreview } from "@/app/editing/preset-preview";

export async function GET(request: Request, { params }: { params: Promise<{ slug: string }> }) {
  return presetPreview(request, "transitions", (await params).slug);
}
