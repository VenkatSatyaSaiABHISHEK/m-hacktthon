"use client";

import { useEffect, useRef, useState } from "react";
import Link from "next/link";
import Image from "next/image";
import {
  Activity,
  ArrowDown,
  ArrowRight,
  ArrowUp,
  ArrowUpRight,
  Brain,
  CalendarDays,
  Check,
  ChevronDown,
  ChevronUp,
  ClipboardCheck,
  Cpu,
  Eye,
  FileCheck2,
  FileText,
  Layers,
  Maximize,
  Minimize,
  Mouse,
  ScanLine,
  ShieldCheck,
  Stethoscope,
  Users,
  Workflow,
} from "lucide-react";
import { Brand } from "@/components/Brand";
import { PatientChat } from "@/components/PatientChat";
import { DoctorCharacter } from "@/components/DoctorCharacter";
import { MODEL_PERF_DATA, DATASET_SPLIT_DATA, MATRIX_COLS, CONFUSION_MATRIX } from "./tour-data";
import "./tour.css";

const chapters = [
  ["home", "Overview"],
  ["problem", "Problem"],
  ["solution", "Solution"],
  ["story", "Workflow"],
  ["architecture", "Models"],
  ["attention", "Scan demo"],
  ["agents", "AI agents"],
  ["performance", "Results"],
  ["portals", "Portals"],
  ["technology", "Technology"],
  ["team", "Team"],
];
const roles = [
  [ScanLine, "MRI team", "Register the patient, upload a scan and follow the analysis."],
  [Stethoscope, "Doctor", "Check the scan and edit the draft. Approve the report with or without a visit."],
  [Users, "Admin", "Manage staff accounts and check that the models and email service are available."],
] as const;
const agents = [
  [Workflow, "Coordinator", "Starts the case and records each step so the team can follow its progress."],
  [Brain, "MRI analysis", "Runs both models and combines their scores for each of the four labels."],
  [Eye, "Attention maps", "Creates a colour map for each model and a combined view."],
  [ShieldCheck, "Safety checks", "Flags disagreement between models and cases where the scores are close."],
  [FileText, "Report writer", "Turns the model results into a short draft for a doctor to review."],
  [ClipboardCheck, "Verification", "Compares the draft with the recorded scores and flags inconsistencies for review."],
] as const;
const maps = [
  ["combined", "Combined"],
  ["resnet", "ResNet18"],
  ["efficient", "EfficientNet-B0"],
];
const number = (i: number) => String(i + 1).padStart(2, "0");

function Choices({
  labels,
  selected,
  pick,
  title,
}: {
  labels: string[];
  selected: number;
  pick: (i: number) => void;
  title: string;
}) {
  return (
    <div className="tour-choices" role="group" aria-label={title}>
      {labels.map((label, i) => (
        <button key={label} aria-pressed={selected === i} onClick={() => pick(i)}>
          {label}
        </button>
      ))}
    </div>
  );
}

function ScanDemo() {
  const [model, setModel] = useState(0);
  const [split, setSplit] = useState(47);
  return (
    <div className="demo-art">
      <div className="scan-split">
        <Image src="/tour/sample.png" alt="MRI from the training dataset" fill unoptimized />
        <Image
          src={"/tour/" + maps[model][0] + ".png"}
          alt={maps[model][1] + " attention map for the glioma class"}
          fill
          unoptimized
          style={{ clipPath: "inset(0 0 0 " + split + "%)" }}
        />
        <div className="divider" style={{ left: split + "%" }}>
          <span>↔</span>
        </div>
        <input
          aria-label="Compare the MRI and attention map"
          type="range"
          min="0"
          max="100"
          value={split}
          onChange={(e) => setSplit(Number(e.target.value))}
        />
        <small>Original</small>
        <small>Grad-CAM</small>
      </div>
      <Choices title="Attention map" labels={maps.map((m) => m[1])} selected={model} pick={setModel} />
    </div>
  );
}

function Results() {
  const [mode, select] = useState(0);
  return (
    <div className="result-plot paper">
      <Choices
        title="Internal evaluation"
        labels={["Accuracy", "F1 score", "Errors", "Data split"]}
        selected={mode}
        pick={select}
      />
      {mode < 2 ? (
        <div key={mode} className="bar-plot">
          <p>{mode ? "Macro F1 score" : "Correct labels"} · 758 test images</p>
          {MODEL_PERF_DATA.map((m, i) => {
            const value = mode ? m.f1 : m.accuracy;
            return (
              <div className="bar-row" key={m.model}>
                <div>
                  {["ResNet18", "EfficientNet-B0", "Combined model"][i]}
                  <strong>{value.toFixed(2)}%</strong>
                </div>
                <div className="track">
                  <i style={{ width: (value - 95) * 20 + "%" }} />
                </div>
              </div>
            );
          })}
          <div className="axis">
            {[95, 96, 97, 98, 99, 100].map((n) => (
              <span key={n}>{n}%</span>
            ))}
          </div>
          <small>Scale starts at 95% to show small differences.</small>
        </div>
      ) : mode === 2 ? (
        <div className="matrix">
          <p>Rows show the actual label. Columns show the prediction.</p>
          <table>
            <thead>
              <tr>
                <th>Actual ↓</th>
                {MATRIX_COLS.map((m, i) => (
                  <th key={m} title={m}>
                    {["Gli.", "Men.", "None", "Pit."][i]}
                  </th>
                ))}
              </tr>
            </thead>
            <tbody>
              {CONFUSION_MATRIX.map(({ label, row }, i) => (
                <tr key={label}>
                  <th>{label}</th>
                  {row.map((n, j) => (
                    <td key={j} className={i === j ? "right" : n ? "wrong" : ""}>
                      {n}
                    </td>
                  ))}
                </tr>
              ))}
            </tbody>
          </table>
          <small>Four meningioma images were labelled “No tumour”. One glioma image was labelled “Meningioma”.</small>
        </div>
      ) : (
        <div className="data-split">
          <p>5,049 images across three groups</p>
          <div className="stack">
            {DATASET_SPLIT_DATA.map((d) => (
              <i key={d.split} style={{ flex: d.images }} />
            ))}
          </div>
          {DATASET_SPLIT_DATA.map((d) => (
            <div key={d.split}>
              <i />
              {d.split}
              <strong>{d.images.toLocaleString("en-US")}</strong>
            </div>
          ))}
        </div>
      )}
    </div>
  );
}

function BrainVisual() {
  return (
    <div aria-hidden="true" className="tour-brain">
      <div className="rings">
        <i />
        <i />
        <i />
      </div>
      <Image src="/brain.png" alt="" width={1448} height={1086} priority sizes="(min-width: 800px) 51vw, 84vw" />
      <div className="brain-label top">
        <ScanLine /> MRI analysis
      </div>
      <div className="brain-label bottom">
        <Stethoscope /> Doctor review
      </div>
    </div>
  );
}

export default function HomePage() {
  const [index, setIndex] = useState(0);
  const [full, setFull] = useState(false);
  const [agent, setAgent] = useState(0);
  const [role, setRole] = useState(1);
  const [menu, setMenu] = useState(false);
  const [fullError, setFullError] = useState(false);
  const root = useRef<HTMLDivElement>(null);
  const deck = useRef<HTMLElement>(null);
  const go = (i: number) => {
    setMenu(false);
    const page = deck.current?.children[i] as HTMLElement | undefined;
    if (page)
      deck.current?.scrollTo({
        top: page.offsetTop,
        behavior: matchMedia("(prefers-reduced-motion: reduce)").matches ? "instant" : "smooth",
      });
  };
  useEffect(() => {
    const scroller = deck.current!;
    function hash() {
      const i = chapters.findIndex(([id]) => "#" + id === location.hash);
      if (i >= 0) scroller.scrollTop = (scroller.children[i] as HTMLElement).offsetTop;
    }
    const measure = () => {
      const mid = scroller.scrollTop + scroller.clientHeight / 2;
      const active = Array.from(scroller.children).findIndex(
        (node) => (node as HTMLElement).offsetTop + node.clientHeight > mid,
      );
      if (active >= 0) setIndex(active);
    };
    function changed() {
      setFull(Boolean(document.fullscreenElement));
    }
    hash();
    measure();
    window.addEventListener("hashchange", hash);
    scroller.addEventListener("scroll", measure, { passive: true });
    document.addEventListener("fullscreenchange", changed);
    return () => {
      window.removeEventListener("hashchange", hash);
      scroller.removeEventListener("scroll", measure);
      document.removeEventListener("fullscreenchange", changed);
    };
  }, []);
  useEffect(() => {
    const key = (e: KeyboardEvent) => {
      if (e.key === "Escape") setMenu(false);
      if (
        e.altKey ||
        e.ctrlKey ||
        e.metaKey ||
        document.querySelector("dialog[open]") ||
        (e.target as HTMLElement).closest("input,textarea,select,[contenteditable=true]")
      )
        return;
      const next =
        ["ArrowDown", "ArrowRight", "PageDown"].includes(e.key) ||
        (e.key === " " && !(e.target as HTMLElement).closest("button,a"));
      const prev = ["ArrowUp", "ArrowLeft", "PageUp"].includes(e.key);
      if (next || prev || e.key === "Home" || e.key === "End") {
        e.preventDefault();
        if (e.repeat) return;
        go(next ? index + 1 : prev ? index - 1 : e.key === "Home" ? 0 : chapters.length - 1);
      }
    };
    window.addEventListener("keydown", key);
    return () => window.removeEventListener("keydown", key);
  }, [index]);
  async function toggle() {
    try {
      if (document.fullscreenElement) await document.exitFullscreen();
      else await root.current!.requestFullscreen();
      setFullError(false);
    } catch {
      setFullError(true);
      setTimeout(() => setFullError(false), 4000);
    }
  }
  const RoleIcon = roles[role][0];
  const section = (n: number) => ({
    id: chapters[n][0],
    className: "scene scene-" + chapters[n][0] + (index === n ? " visible" : ""),
    "aria-label": number(n) + " " + chapters[n][1],
  });
  return (
    <div ref={root} className="tour">
      <header className="tour-head">
        <button aria-label="CareSync MRI home" onClick={() => go(0)}>
          <Brand />
        </button>
        <div className="hidden lg:flex items-center gap-3">
          <span className="inline-flex items-center gap-1.5 rounded-full bg-white/80 px-3 py-1.5 text-xs font-semibold text-slate-700 ring-1 ring-slate-200/80 backdrop-blur-sm">
            <span className="h-2 w-2 rounded-full bg-emerald-500" />
            99.34% Ensemble
          </span>
          <span className="inline-flex items-center gap-1.5 rounded-full bg-white/80 px-3 py-1.5 text-xs font-semibold text-slate-700 ring-1 ring-slate-200/80 backdrop-blur-sm">
            Dual Grad-CAM
          </span>
          <span className="inline-flex items-center gap-1.5 rounded-full bg-white/80 px-3 py-1.5 text-xs font-semibold text-slate-700 ring-1 ring-slate-200/80 backdrop-blur-sm">
            6-Agent Google ADK
          </span>
          <a
            href="https://brain-tumor-analysis-dw8q.onrender.com/"
            target="_blank"
            rel="noopener noreferrer"
            className="inline-flex items-center gap-1.5 rounded-full bg-blue-600 px-3.5 py-1.5 text-xs font-semibold text-white shadow-sm shadow-blue-600/25 ring-2 ring-blue-100 transition hover:bg-blue-700"
          >
            Future Deep Learning Model
            <ArrowUpRight size={14} />
          </a>
        </div>
        <div className="head-tools">
          <button className="menu-button" aria-expanded={menu} onClick={() => setMenu(!menu)}>
            Slides <ChevronDown size={15} />
          </button>
          <button
            className="full-button"
            aria-label={full ? "Exit full screen" : "Enter full screen"}
            title={full ? "Exit full screen" : "Enter full screen"}
            onClick={toggle}
          >
            {full ? <Minimize size={19} /> : <Maximize size={19} />}
          </button>
          <Link href="/login" className="sign-in">
            Sign in <ArrowUpRight size={17} />
          </Link>
        </div>
        {fullError && (
          <p role="status" className="full-error">
            Full screen is unavailable here. Try your browser’s full-screen mode.
          </p>
        )}
      </header>
      <main ref={deck} aria-label="CareSync MRI presentation" onClick={() => setMenu(false)}>
        <section {...section(0)}>
          <svg className="tour-wave" viewBox="0 0 1600 520" preserveAspectRatio="none" aria-hidden="true">
            {Array.from({ length: 23 }, (_, i) => (
              <path
                key={i}
                d={
                  "M-20 " +
                  (240 + i * 8) +
                  " C 380 " +
                  (50 + i * 14) +
                  " 530 " +
                  (570 - i * 9) +
                  " 920 " +
                  (290 + i * 4) +
                  " S 1370 " +
                  (50 + i * 15) +
                  " 1660 " +
                  (40 + i * 7)
                }
              />
            ))}
          </svg>
          <div className="spread">
            <div className="copy">
              <div className="kicker">
                <Activity size={20} /> AI-assisted brain MRI
              </div>
              <h1>
                From scan
                <br />
                <em>to report.</em>
              </h1>
              <p>Follow a brain MRI from the first upload to the moment a doctor approves the report.</p>
              <div className="start-actions">
                <button className="tour-primary" onClick={() => go(1)}>
                  Start the tour <ArrowDown size={19} />
                </button>
                <Link href="/login">
                  Open portal <ArrowUpRight size={17} />
                </Link>
              </div>
              <small className="team-credit">
                A research prototype by <strong>Team Avishkar</strong>
              </small>
            </div>
            <BrainVisual />
          </div>
        </section>
        <section {...section(1)}>
          <div className="spread">
            <div className="copy">
              <div className="kicker">The problem &middot; Hyderabad</div>
              <h2>
                My scan is done.
                <br />
                <em>What next?</em>
              </h2>
              <p>
                Imagine a patient in Hyderabad. She had her MRI in Kukatpally and plans to see a doctor in Banjara
                Hills. Before crossing town, she needs three answers.
              </p>
              <small>Illustrative patient journey</small>
            </div>
            <div className="paper city-story">
              <div className="city-path">
                <span>Kukatpally</span>
                <span>Banjara Hills</span>
              </div>
              <div className="question">
                <FileText />
                Is my report ready?
              </div>
              <div className="question">
                <Stethoscope />
                Has a doctor reviewed it?
              </div>
              <div className="question">
                <CalendarDays />
                When should I visit?
              </div>
            </div>
          </div>
        </section>
        <section {...section(2)}>
          <div className="spread">
            <div className="copy">
              <div className="kicker">The solution</div>
              <h2>
                Check first.
                <br />
                <em>Then travel.</em>
              </h2>
              <p>
                She signs in to CareSync. She can read the approved report and choose a time that works before she
                leaves home.
              </p>
              <button
                className="tour-primary mt-6"
                onClick={() =>
                  root.current?.querySelector<HTMLButtonElement>('button[aria-controls="patient-chat"]')?.click()
                }
              >
                Try the assistant <ArrowRight size={17} />
              </button>
            </div>
            <div className="paper example-chat">
              <small>Example conversation</small>
              <p>Is my MRI report ready?</p>
              <p>Your doctor has approved your report. Would you like a visit?</p>
              <p>Yes, on Friday.</p>
              <p>10:30 am is available. Would you like to confirm?</p>
            </div>
          </div>
        </section>
        <section {...section(3)}>
          <div className="spread">
            <div className="copy">
              <div className="kicker">The care journey</div>
              <h2>
                What happens
                <br />
                <em>after a scan?</em>
              </h2>
              <p>Three people need different things from the same scan. One case keeps their work together.</p>
              <div className="guide">
                <div>{index === 3 && <DoctorCharacter className="story-doctor" />}</div>
                <span>“I check the scan and the draft before I share the report.”</span>
              </div>
            </div>
            <ol className="journey">
              {(
                [
                  [
                    ScanLine,
                    "The MRI team uploads a scan",
                    "A technician checks the patient details and adds the image.",
                  ],
                  [
                    Cpu,
                    "AI prepares a draft",
                    "Two models analyse the image. The system shows scores and attention maps.",
                  ],
                  [
                    Stethoscope,
                    "A doctor reviews the draft",
                    "The doctor checks the scan, edits the report and decides whether to book a visit.",
                  ],
                  [
                    FileCheck2,
                    "The patient gets the result",
                    "An email shares the approved PDF or visit time. Patients can check anytime in CareSync Assistant using email and phone.",
                  ],
                ] as const
              ).map(([Icon, title, detail], i) => {
                return (
                  <li key={i} style={{ animationDelay: i * 110 + "ms" }}>
                    <span>
                      <Icon />
                    </span>
                    <div>
                      <h3>{title}</h3>
                      <p>{detail}</p>
                    </div>
                  </li>
                );
              })}
            </ol>
          </div>
        </section>
        <section {...section(4)}>
          <div className="spread">
            <div className="copy">
              <div className="kicker">Image analysis</div>
              <h2>
                One scan.
                <br />
                <em>Two models.</em>
              </h2>
              <p>
                Each model gives four labels a score. CareSync combines the scores and flags cases where the models
                disagree.
              </p>
              <small>These scores do not measure the chance of a diagnosis.</small>
            </div>
            <div className="model-flow">
              <div className="input-node">
                <ScanLine />
                Brain MRI
              </div>
              <svg viewBox="0 0 400 52" preserveAspectRatio="none" aria-hidden="true">
                <path d="M200 0V12Q200 26 186 26H114Q100 26 100 40V52 M200 0V12Q200 26 214 26H286Q300 26 300 40V52" />
              </svg>
              <div className="branches">
                <div>
                  <Cpu />
                  <strong>ResNet18</strong>
                  <b>30%</b> weight
                </div>
                <div>
                  <Layers />
                  <strong>EfficientNet-B0</strong>
                  <b>70%</b> weight
                </div>
              </div>
              <svg viewBox="0 0 400 52" preserveAspectRatio="none" aria-hidden="true">
                <path d="M100 0V12Q100 26 114 26H186Q200 26 200 40V52 M300 0V12Q300 26 286 26H214Q200 26 200 40V52" />
              </svg>
              <div className="output-node">
                <strong>Combined scores</strong>
                <p>Glioma · Meningioma · No tumour · Pituitary tumour</p>
              </div>
            </div>
          </div>
        </section>
        <section {...section(5)}>
          <div className="spread">
            <div className="copy">
              <div className="kicker">Interactive scan demo</div>
              <h2>
                Where did the
                <br />
                <em>models look?</em>
              </h2>
              <p>
                Drag the divider to compare the original MRI with a Grad-CAM map. Warmer colours show which areas
                influenced the score more.
              </p>
              <small>
                Training example · Glioma class
                <br />
                The colours cannot confirm a tumour, its size or its boundaries.
              </small>
            </div>
            <ScanDemo />
          </div>
        </section>
        <section {...section(6)}>
          <div className="spread">
            <div className="copy">
              <div className="kicker">Behind the scenes</div>
              <h2>
                Six steps to
                <br />
                <em>a draft.</em>
              </h2>
              <p>Choose a step to see how the six agents work together.</p>
              <div className="agent-answer" aria-live="polite">
                <strong>
                  {number(agent)} &nbsp; {agents[agent][1]}
                </strong>
                <p key={agent}>{agents[agent][2]}</p>
              </div>
            </div>
            <div className="agents">
              {agents.map(([Icon, title], i) => (
                <button key={title} onClick={() => setAgent(i)} aria-pressed={i === agent}>
                  <span>{number(i)}</span>
                  <Icon />
                  <strong>{title}</strong>
                  <ArrowRight size={18} />
                </button>
              ))}
            </div>
          </div>
        </section>
        <section {...section(7)}>
          <div className="spread">
            <div className="copy">
              <div className="kicker">Internal test results</div>
              <h2>
                753 correct.
                <br />
                <em>5 mistakes.</em>
              </h2>
              <p>
                The combined model matched the dataset label on 99.34% of 758 test images. It missed four tumour images.
              </p>
              <small>These results come from one internal test. Performance in other hospitals is unknown.</small>
            </div>
            <Results />
          </div>
        </section>
        <section {...section(8)}>
          <div className="spread">
            <div className="copy">
              <div className="kicker">Connected portals</div>
              <h2>
                Who sees
                <br />
                <em>what?</em>
              </h2>
              <p>Each person signs in to a workspace for their part of the process.</p>
              <div className="role-picks">
                {roles.map(([Icon, name], i) => (
                  <button aria-pressed={role === i} key={name} onClick={() => setRole(i)}>
                    <Icon size={17} />
                    {name}
                  </button>
                ))}
              </div>
            </div>
            <div className="paper role-demo" key={role}>
              <div className="role-top">
                <RoleIcon />
                <small>Example workspace</small>
              </div>
              <h3>{roles[role][1]} portal</h3>
              <p>{roles[role][2]}</p>
              {[
                ["Patient details", "MRI upload", "Analysis progress"],
                ["Original scan and attention maps", "Editable report", "Optional appointment"],
                ["Staff accounts", "Doctor availability", "System health"],
              ][role].map((line, i) => (
                <div className="role-line" key={line}>
                  {i === 2 && role === 1 ? <CalendarDays size={19} /> : <Check size={19} />}
                  {line}
                </div>
              ))}
            </div>
          </div>
        </section>
        <section {...section(9)}>
          <div className="spread">
            <div className="copy">
              <div className="kicker">Technology</div>
              <h2>
                How it
                <br />
                <em>works.</em>
              </h2>
              <p>
                The website handles patient requests. The server checks access, runs the models and saves the results
                for review.
              </p>
            </div>
            <div className="paper tools-list">
              {[
                ["Next.js and React", "Show the portal, charts and guided chat."],
                ["FastAPI and Supabase", "Check access and store scans, reports and visits."],
                ["PyTorch and Grad-CAM", "Score the image and show what influenced the models."],
                ["Google ADK and Groq", "Organise the six steps and write the draft."],
                ["Gmail", "Send an update after the doctor approves the report."],
              ].map(([tool, description]) => (
                <div key={tool}>
                  <strong>{tool}</strong>
                  <p>{description}</p>
                </div>
              ))}
            </div>
          </div>
        </section>
        <section {...section(10)}>
          <div className="spread">
            <div className="copy">
              <div className="kicker">Team Avishkar</div>
              <h2>
                AI assists.
                <br />
                <em>Doctors decide.</em>
              </h2>
              <p>
                CareSync MRI is a research prototype. Next, we want to test it with radiologists across hospitals and
                support full 3D scans.
              </p>
              <div className="start-actions">
                <Link href="/login" className="tour-primary">
                  Open portal <ArrowUpRight size={18} />
                </Link>
                <button onClick={() => go(0)}>
                  Restart tour <ArrowUp size={16} />
                </button>
              </div>
            </div>
            <div className="credits">
              <h3>Meet the team</h3>
              {[
                ["23B21A4565", "Chinthalapudi Venkata Satya Sai Abhishek"],
                ["23B21A4544", "Rudravarapu Veera Bhadra Sai"],
                ["23B21A4536", "Kurapati Srinivasa Bhaskar"],
              ].map(([id, name]) => (
                <div key={id}>
                  <small>{id}</small>
                  <strong>{name}</strong>
                </div>
              ))}
            </div>
          </div>
        </section>
      </main>
      <footer className="tour-foot">
        <div className="step-arrows">
          <button disabled={!index} aria-label="Previous slide" onClick={() => go(index - 1)}>
            <ChevronUp />
          </button>
          <button disabled={index === chapters.length - 1} aria-label="Next slide" onClick={() => go(index + 1)}>
            <ChevronDown />
          </button>
        </div>
        <div className="tour-meter">
          <span aria-live="polite">
            <b>{number(index)}</b> / {number(chapters.length - 1)}
            <span className="sr-only"> {chapters[index][1]}</span>
          </span>
          <div>
            {chapters.map(([id, label], i) => (
              <button
                key={id}
                aria-label={"Go to " + label}
                title={label}
                onClick={() => go(i)}
                aria-current={i === index ? "step" : undefined}
              />
            ))}
          </div>
        </div>
        <button className="scroll-tip" onClick={() => go((index + 1) % chapters.length)}>
          <Mouse size={17} />
          {index === chapters.length - 1 ? "Back to start" : "Scroll to explore"}
        </button>
      </footer>
      <PatientChat />
    </div>
  );
}
