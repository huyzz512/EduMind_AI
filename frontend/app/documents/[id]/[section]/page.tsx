import { notFound } from "next/navigation";
import DocumentDetail, { type WorkspaceSection } from "@/components/document-detail";

const allowed = ["summary", "flashcards", "mindmap", "quiz", "sources", "quality", "ai-v2"] as const;

export default async function DocumentWorkspacePage({ params }: { params: Promise<{ id: string; section: string }> }) {
  const { id, section } = await params;
  if (!allowed.some(s => s === section)) notFound();
  return <DocumentDetail documentId={id} jobId={null} section={section as WorkspaceSection}/>;
}
