"use client";

import { useEffect, useRef, useState } from "react";
import { ArrowRight, LockKeyhole, Mail, Phone } from "lucide-react";
import { ApiError, chatRequest } from "@/lib/api";
import type { AuthUser } from "@/types";

type Step = "contact" | "pin" | "setup" | "code";
const field = "w-full rounded-xl border border-slate-200 bg-white px-3 py-3 text-base text-slate-900 shadow-sm outline-none focus:border-blue-500 focus:ring-4 focus:ring-blue-100";
const prompts = {
 contact:"Please enter the email and phone number you gave your clinic.",
 pin:"Enter your 6-digit patient PIN to continue.",
 setup:"First visit? Request a verification code to set up access to your clinic record.",
 code:"If your details match a clinic record, you’ll receive an email code. Enter it within 10 minutes and choose a PIN.",
};
const labels={contact:"Continue",pin:"Sign in",setup:"Email me a code",code:"Set PIN and sign in"};

export function ChatSignIn({onVerified}:{onVerified:(token:string)=>void}){
 const [step,setStep]=useState<Step>("contact")
 const [email,setEmail]=useState("")
 const [phone,setPhone]=useState("")
 const [error,setError]=useState("")
 const [busy,setBusy]=useState(false)
 const pending=useRef<AbortController|null>(null)
 useEffect(()=>()=>pending.current?.abort(),[])
 async function submit(event:React.FormEvent<HTMLFormElement>){
 event.preventDefault()
 if(busy)return
 const form=event.currentTarget
 const data=new FormData(form)
 const contact={email:email.trim(),phone:phone.trim()}
 if(contact.phone.replace(/\D/g,"").length<7){setError("Please check your phone number.");return}
 const controller=new AbortController()
 pending.current=controller
 const post=<T,>(path:string,body:object)=>chatRequest<T>(path,null,{method:"POST",body:JSON.stringify(body),signal:controller.signal})
 setError("")
 setBusy(true)
 let activated=false
 try{
 if(step==="contact"){
 try{
 const profile=await post<{role:string}>("auth/lookup-email",{email:contact.email})
 if(profile.role!=="patient"){setError("Use the email on your patient record. Staff can sign in from the main menu.");return}
 setStep("pin")
 }catch(err){
 if(err instanceof ApiError&&err.status===404)setStep("setup")
 else throw err
 }
 return
 }
 if(step==="setup"){
 await post("patient-access/code",contact)
 setStep("code")
 return
 }
 const pin=String(data.get("pin"))
 form.reset()
 if(step==="code"){
 await post("patient-access/activate",{...contact,pin,code:data.get("code")})
 activated=true
 setStep("pin")
 }
 const result=await post<{user:AuthUser;access_token:string}>("auth/login",{...contact,pin})
 if(result.user.role!=="patient"||!result.user.patient_id||!result.access_token){setError("Please contact your clinic to link your patient record.");return}
 if(!controller.signal.aborted)onVerified(result.access_token)
 }catch(err){
 if(activated)setError("Your PIN is ready. Sign in to continue.")
 else if(err instanceof ApiError&&err.status===401)setError("Check your email, phone number and PIN.")
 else if(err instanceof ApiError&&err.status===400)setError(err.message)
 else setError("We couldn’t verify your details. Please try again or contact the clinic.")
 }finally{setBusy(false)}
 }
 return <form onSubmit={submit} autoComplete="off" className="space-y-4">
 <p role="status" className="w-fit rounded-2xl rounded-bl-sm bg-white px-4 py-3 shadow-sm">{prompts[step]}</p>
 <fieldset disabled={busy} key={step} className="space-y-3 text-sm font-medium">
 {step==="contact"?<>
 <label className="block">Email address<span className="relative mt-1 block"><Mail size={17} className="absolute top-4 left-3 text-slate-400"/><input required type="email" value={email} onChange={e=>setEmail(e.target.value)} className={field+" pl-10"} placeholder="you@example.com"/></span></label>
 <label className="block">Phone number<span className="relative mt-1 block"><Phone size={17} className="absolute top-4 left-3 text-slate-400"/><input required type="tel" minLength={7} maxLength={25} value={phone} onChange={e=>setPhone(e.target.value)} className={field+" pl-10"} placeholder="Your phone number"/></span></label>
 </>:<div className="flex items-center justify-between gap-2 rounded-xl bg-blue-50 px-3 py-2 text-xs text-blue-900"><span className="truncate">{email} · •••• {phone.slice(-4)}</span><button type="button" className="font-semibold text-blue-700" onClick={()=>{setStep("contact");setError("")}}>Edit</button></div>}
 {step==="code"&&<label className="block">Email code<input className={field+" mt-1"} name="code" required inputMode="numeric" autoComplete="one-time-code" pattern="[0-9]{6}" maxLength={6}/></label>}
 {(step==="pin"||step==="code")&&<label className="block">{step==="pin"?"6-digit PIN":"Choose a 6-digit PIN"}<input className={field+" mt-1 text-center tracking-[.6em]"} type="password" name="pin" autoComplete="off" required inputMode="numeric" pattern="[0-9]{6}" maxLength={6}/></label>}
 {error&&<p role="alert" className="text-red-700">{error}</p>}
 <button disabled={busy} className="flex w-full items-center justify-center gap-2 rounded-xl bg-blue-600 py-3 font-semibold text-white hover:bg-blue-700 disabled:opacity-60">{busy?"Please wait…":labels[step]}<ArrowRight size={16}/></button>
 </fieldset>
 <p className="flex items-center justify-center gap-1.5 text-xs text-slate-600"><LockKeyhole size={13}/>Closing chat signs you out.</p>
 </form>
}
