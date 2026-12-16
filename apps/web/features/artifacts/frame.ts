import { artifactViewUrl } from "@/lib/api/artifacts";

/**
 * The frame an html or svg artifact is shown in. Its content is agent-written, so untrusted:
 * scripts may run, but without allow-same-origin the page is an opaque origin (no moloko
 * cookies, storage or API), and without allow-top-navigation, allow-popups or allow-forms it
 * cannot leave the frame. The served document adds a CSP with no network at all.
 */
export const ARTIFACT_SANDBOX = "allow-scripts";

export function artifactFrameProps(id: string, version: number, title: string) {
  return {
    src: artifactViewUrl(id, version),
    sandbox: ARTIFACT_SANDBOX,
    referrerPolicy: "no-referrer" as const,
    title,
  };
}
