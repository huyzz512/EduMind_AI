import DocumentDetail from "@/components/document-detail";

// Next.js App Router 15 truyen params va searchParams duoi dang Promise.
export default async function DocumentDetailPage({
  params, searchParams,
}: {
  params: Promise<{ id: string }>;
  searchParams: Promise<{ job?: string | string[] }>;
}) {
  const [route, query] = await Promise.all([params, searchParams]);
  return <DocumentDetail documentId={route.id} jobId={typeof query.job === "string" ? query.job : null} section="reader" />;
}
