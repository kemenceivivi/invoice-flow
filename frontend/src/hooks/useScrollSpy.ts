import { useEffect, useState } from "react";

/** Id of the section currently in view (the first one while the page is scrolled to the top). */
export function useScrollSpy(ids: string[]): string {
  const first = ids[0] ?? "";
  const [active, setActive] = useState(first);
  const key = ids.join(",");

  useEffect(() => {
    const atTop = (): boolean => window.scrollY <= 8;
    const spy = new IntersectionObserver(
      (entries) => {
        entries.forEach((e) => {
          if (e.isIntersecting) setActive(atTop() ? first : e.target.id);
        });
      },
      { rootMargin: "-20% 0px -70% 0px" },
    );
    key.split(",").forEach((id) => {
      const el = document.getElementById(id);
      if (el) spy.observe(el);
    });
    const onScroll = (): void => {
      if (atTop()) setActive(first);
    };
    window.addEventListener("scroll", onScroll, { passive: true });
    return () => {
      spy.disconnect();
      window.removeEventListener("scroll", onScroll);
    };
  }, [key, first]);

  return active;
}
