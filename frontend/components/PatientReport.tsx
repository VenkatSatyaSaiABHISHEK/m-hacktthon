"use client";
import { useEffect, useState } from "react";
import { Download } from "lucide-react";
import { api, chatAsset, chatRequest, getAuthorizedAssetUrl } from "@/lib/api";
import { Button, ErrorBanner, Skeleton, StatusBadge } from "@/components/ui";
import type { ReportRecord } from "@/types";
// Remount all report content, including the PDF link and scan, together on a case change.
function ChatFile({path,token,pdf=false}:{path:string;token:string;pdf?:boolean}){
 const [url,setUrl]=useState("")
 const [failed,setFailed]=useState(false)
 useEffect(()=>{
 const controller=new AbortController()
 let source=""
 chatAsset(path,token,controller.signal).then(blob=>{
 if(!controller.signal.aborted){source=URL.createObjectURL(blob);setUrl(source)}
 }).catch(()=>{if(!controller.signal.aborted)setFailed(true)})
 return ()=>{controller.abort();if(source)URL.revokeObjectURL(source)}
 },[path,token])
 if(failed)return <p role="alert">Could not load the {pdf?"PDF":"scan"}.</p>
 if(!url)return <p>Loading {pdf?"PDF":"scan"}...</p>
 return pdf?<a href={url} download="MRI-report.pdf" className="inline-flex items-center gap-2 text-sm font-semibold text-blue-700"><Download size={16}/>Download approved PDF</a>:<img className="max-h-[45dvh] w-full rounded-lg bg-slate-950 object-contain" src={url} alt="Authorized MRI scan"/>
}
export function PatientReport({ selectedCaseId,token }: { selectedCaseId: string;token?:string }) {
  const [selectedReport, setReport] = useState<ReportRecord | null>(null);
  const [failed, setFailed] = useState(false);
  const [attempt, setAttempt] = useState(0);
  useEffect(() => {
    const controller = new AbortController();
    const request=token?chatRequest<{report:ReportRecord}>(`reports/${selectedCaseId}`,token,{signal:controller.signal}):api.getReport(selectedCaseId,controller.signal)
    request
      .then(({ report }) => {
        if (controller.signal.aborted) return;
        if (report.case_id !== selectedCaseId || report.status !== "approved") {
          setFailed(true);
          return;
        }
        setReport(report);
      })
      .catch(() => {
        if (!controller.signal.aborted) setFailed(true);
      });
    return () => controller.abort();
  }, [selectedCaseId, attempt, token]);
  if (failed)
    return (
      <div className="space-y-3" role="alert">
        <ErrorBanner message="Unable to open this report. Please try again." />
        <Button
          variant="outline"
          onClick={() => {
            setFailed(false);
            setAttempt((n) => n + 1);
          }}
        >
          Retry report
        </Button>
      </div>
    );
  if (!selectedReport)
    return (
      <div role="status" className="space-y-3 text-sm text-slate-600">
        Loading approved report...
        <Skeleton className="h-28" />
      </div>
    );
  return (
    <div className="space-y-4 rounded-xl border border-slate-200 p-4 dark:border-slate-800">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <div>
          <p className="text-sm font-semibold text-slate-900">Brain MRI Consultation Report</p>
          <p className="text-xs text-slate-500">Published: {selectedReport.approved_at?.slice(0, 10)}</p>
          <div className="mt-1">
            <StatusBadge status={selectedReport.status} />
          </div>
        </div>
        {selectedReport.has_pdf && (token?<ChatFile path={`reports/${selectedCaseId}/pdf`} token={token} pdf/>:
          <a
            href={getAuthorizedAssetUrl(`/api/v1/reports/${selectedCaseId}/pdf`)}
            className="inline-flex items-center gap-2 rounded-lg bg-blue-600 px-3 py-2 text-sm font-medium text-white hover:bg-blue-700"
            target="_blank"
            rel="noreferrer"
          >
            <Download className="h-4 w-4" />
            Download Approved PDF
          </a>
        )}
      </div>

      <div className="space-y-2 text-sm">
        <p className="font-semibold">Doctor&apos;s Report</p>
        <p className="whitespace-pre-wrap text-slate-700 dark:text-slate-300">{selectedReport.doctor_report_text}</p>
      </div>

      {selectedReport.clinical_observations && (
        <div className="space-y-1 text-sm">
          <p className="font-semibold">Clinical Observations</p>
          <p className="text-slate-700 dark:text-slate-300">{selectedReport.clinical_observations}</p>
        </div>
      )}

      {selectedReport.doctor_recommendations && (
        <div className="space-y-1 text-sm">
          <p className="font-semibold">Recommendations</p>
          <p className="text-slate-700 dark:text-slate-300">{selectedReport.doctor_recommendations}</p>
        </div>
      )}

      <div>
        <p className="mb-2 text-xs font-semibold text-slate-500">Authorized MRI Scan</p>
        {token?<ChatFile path={`cases/${selectedCaseId}/image`} token={token}/>:<img
          src={getAuthorizedAssetUrl(`/api/v1/cases/${selectedCaseId}/image`)}
          alt="Authorized MRI Scan"
          className="h-48 rounded-lg bg-slate-950 object-contain"
        />}
      </div>
    </div>
  );
}
