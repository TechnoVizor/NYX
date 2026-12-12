import type { Facts } from "@/lib/tour/progress";
import type { TourView } from "@/lib/tour/tour";

/** What a tour card says and where it points. `target` is a data-tour id; none = a centred card without a spotlight. */
export type StepCopy = {
  name: string;
  title: string;
  body: string;
  hint?: string;
  target?: string;
  primary?: { label: string; ack?: boolean; href?: string };
};

/** A translator for the root of the messages: keys read "tour.<step>.<variant>.title" and so on. */
export type T = (key: string, values?: Record<string, string>) => string;

/** Points at the step's own element on its page, or at the menu item that leads there. */
function on(t: T, pathname: string, page: (p: string) => boolean, target: string, nav: string, open: string) {
  return page(pathname) ? { target } : { target: nav, hint: t("tour.openFirst", { page: t(`nav.${open}`) }) };
}

export function copyFor(view: NonNullable<TourView>, f: Facts, pathname: string, t: T): StepCopy {
  const home = (p: string) => p === "/app/dashboard";
  const k = `tour.${view.step}.${view.variant}`;
  const base = (name: string) => ({ name: t(`tour.names.${name}`), title: t(`${k}.title`), body: t(`${k}.body`) });
  switch (`${view.step}/${view.variant}`) {
    case "welcome/default":
      return { ...base("hello"), target: home(pathname) ? "home-steps" : undefined, primary: { label: t("tour.showMe"), ack: true } };
    case "target/default":
      return { ...base("targets"), ...on(t, pathname, (p) => p === "/app/targets", "target-form", "nav-targets", "targets") };
    case "target/done":
      return { ...base("targets"), primary: { label: t("tour.next"), ack: true }, target: pathname === "/app/targets" ? "target-form" : "nav-targets" };
    case "target/waiting-admin":
      return base("targets");
    case "scan/default":
      return { ...base("scan"), ...on(t, pathname, home, "quick-scan", "nav-home", "home") };
    case "scan/done":
      return { ...base("scan"), primary: { label: t("tour.next"), ack: true }, target: "nav-scans" };
    case "scan/scan-running":
      return { ...base("scan"), primary: { label: t("tour.watchScan"), href: `/app/scans/${f.scans[0]?.id}` } };
    case "scan/scan-failed":
      return {
        name: t("tour.names.scan"),
        title: t(`${k}.title`),
        // The reason is the scan's own error, already in the viewer's language when the API sentence is known.
        body: `${f.scans[0]?.error ?? t("tour.scan.scan-failed.stopped")} ${t(`${k}.body`)}`,
        primary: { label: t("tour.runAgain"), href: "/app/dashboard#quick-scan" },
        ...on(t, pathname, home, "quick-scan", "nav-home", "home"),
      };
    case "findings/no-findings":
      return { ...base("findings"), primary: { label: t("tour.finish"), ack: true } };
    case "findings/default":
      return { ...base("findings"), primary: { label: t("tour.gotIt"), ack: true }, ...on(t, pathname, (p) => p === "/app/findings", "finding-row", "nav-findings", "findings") };
    case "review/done":
      return {
        ...base("review"),
        primary: { label: t("tour.finish"), ack: true },
        ...(pathname.startsWith("/app/findings/") ? { target: "review" } : pathname === "/app/findings" ? { target: "finding-row" } : { target: "nav-findings" }),
      };
    default:
      return {
        ...base("review"),
        ...(pathname.startsWith("/app/findings/")
          ? { target: "review" }
          : pathname === "/app/findings"
            ? { target: "finding-row", hint: t("tour.openOne") }
            : { target: "nav-findings", hint: t("tour.openFirst", { page: t("nav.findings") }) }),
      };
  }
}
