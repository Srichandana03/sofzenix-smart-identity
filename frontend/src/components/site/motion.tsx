"use client";

/**
 * Website motion (client request 2026-12-17). Lightweight: CSS transforms and opacity, one IntersectionObserver and
 * pointer handlers throttled with requestAnimationFrame. Nothing here hides content by itself: `.motion` is added
 * to <html> only after elements already on screen are marked visible, so without JavaScript (or with reduced
 * motion, see globals.css) everything simply shows in place.
 */
import { type ReactNode, useEffect, useRef } from "react";

const reduced = () => window.matchMedia("(prefers-reduced-motion: reduce)").matches;
const finePointer = () => window.matchMedia("(hover: hover) and (pointer: fine)").matches;

/** Reveals `.rise` / `[data-reveal]` elements as they scroll into view (once each). */
export function RevealOnScroll() {
  useEffect(() => {
    const root = document.documentElement;
    const els = Array.from(document.querySelectorAll<HTMLElement>(".rise, [data-reveal]"));
    if (reduced() || !("IntersectionObserver" in window)) return;
    const vh = window.innerHeight;
    for (const el of els) {
      const r = el.getBoundingClientRect();
      if (r.top < vh * 0.92 && r.bottom > 0) el.classList.add("is-in"); // already on screen: never hidden
    }
    const io = new IntersectionObserver((entries) => {
      for (const e of entries) {
        if (e.isIntersecting) {
          e.target.classList.add("is-in");
          io.unobserve(e.target);
        }
      }
    }, { rootMargin: "0px 0px -8% 0px", threshold: 0.12 });
    els.filter((el) => !el.classList.contains("is-in")).forEach((el) => io.observe(el));
    root.classList.add("motion");
    return () => {
      io.disconnect();
      root.classList.remove("motion");
      els.forEach((el) => el.classList.add("is-in"));
    };
  }, []);
  return null;
}

/** A gentle 3D tilt that follows the pointer (desktop mice and trackpads only; at most a few degrees). */
export function Tilt({ children, className, max = 4 }: { children: ReactNode; className?: string; max?: number }) {
  const ref = useRef<HTMLDivElement>(null);
  useEffect(() => {
    const el = ref.current;
    if (!el || reduced() || !finePointer()) return;
    let frame = 0;
    const move = (e: PointerEvent) => {
      const r = el.getBoundingClientRect();
      const x = (e.clientX - r.left) / r.width - 0.5;
      const y = (e.clientY - r.top) / r.height - 0.5;
      cancelAnimationFrame(frame);
      frame = requestAnimationFrame(() => {
        el.style.setProperty("--rx", `${(-y * max).toFixed(2)}deg`);
        el.style.setProperty("--ry", `${(x * max).toFixed(2)}deg`);
        el.style.setProperty("--gx", `${((x + 0.5) * 100).toFixed(1)}%`);
        el.style.setProperty("--gy", `${((y + 0.5) * 100).toFixed(1)}%`);
      });
    };
    const leave = () => {
      cancelAnimationFrame(frame);
      el.style.setProperty("--rx", "0deg");
      el.style.setProperty("--ry", "0deg");
    };
    el.addEventListener("pointermove", move);
    el.addEventListener("pointerleave", leave);
    return () => {
      cancelAnimationFrame(frame);
      el.removeEventListener("pointermove", move);
      el.removeEventListener("pointerleave", leave);
    };
  }, [max]);
  return <div ref={ref} className={`tilt ${className ?? ""}`}>{children}</div>;
}

/** Hero depth: the studio picture drifts slightly against the pointer and scrolls a little slower than the page. */
export function HeroDepth({ targetId }: { targetId: string }) {
  useEffect(() => {
    const el = document.getElementById(targetId);
    if (!el || reduced()) return;
    let frame = 0;
    let px = 0;
    let py = 0;
    const apply = () => {
      frame = 0;
      const sy = Math.min(window.scrollY, window.innerHeight);
      el.style.setProperty("--hx", `${(px * -12).toFixed(1)}px`);
      el.style.setProperty("--hy", `${(py * -8 + sy * 0.12).toFixed(1)}px`);
    };
    const queue = () => { if (!frame) frame = requestAnimationFrame(apply); };
    const move = (e: PointerEvent) => {
      px = e.clientX / window.innerWidth - 0.5;
      py = e.clientY / window.innerHeight - 0.5;
      queue();
    };
    window.addEventListener("scroll", queue, { passive: true });
    if (finePointer()) window.addEventListener("pointermove", move, { passive: true });
    return () => {
      cancelAnimationFrame(frame);
      window.removeEventListener("scroll", queue);
      window.removeEventListener("pointermove", move);
    };
  }, [targetId]);
  return null;
}
