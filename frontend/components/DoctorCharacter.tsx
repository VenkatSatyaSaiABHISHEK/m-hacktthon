"use client";
import React, { useRef } from "react";

export function DoctorCharacter({ className = "login-character" }: { className?: string }) {
  const host = useRef<HTMLDivElement>(null);
  React.useEffect(() => {
    let disposed = false;
    let animation: import("lottie-web").AnimationItem | undefined;
    const motion = window.matchMedia("(prefers-reduced-motion: reduce)");
    const update = () => (motion.matches ? animation?.goToAndStop(0, true) : animation?.play());
    import("lottie-web").then(({ default: lottie }) => {
      if (disposed || !host.current) return;
      animation = lottie.loadAnimation({
        container: host.current,
        renderer: "svg",
        path: "/doctor.json",
        loop: true,
        autoplay: !motion.matches,
      });
      motion.addEventListener("change", update);
    });
    return () => {
      disposed = true;
      motion.removeEventListener("change", update);
      animation?.destroy();
    };
  }, []);
  return (
    <div aria-hidden="true" className={className}>
      <span className="doctor-orbit" />
      <div ref={host} />
    </div>
  );
}
