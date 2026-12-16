/** What an `![alt](src)` in a model's answer may show. Model output is untrusted: an image
 *  that loads by itself from any address could carry data out (`?q=secret`), so only a
 *  picture in the task's own folder is drawn (through the authenticated API); a web address
 *  becomes a plain link, anything else its alt text. */

const PICTURE = /\.(png|jpe?g|webp|gif)$/i;
const SCHEME = /^[a-z][a-z0-9+.-]*:/i;

/** The workspace-relative path an answer names, or null when it is not a workspace picture. */
export function workspacePicture(src: string | undefined): string | null {
  if (!src) return null;
  let path = src.trim();
  if (
    !path ||
    SCHEME.test(path) ||
    path.startsWith("//") ||
    path.includes("\\")
  )
    return null;
  path = path.replace(/^\/workspace\//, "").replace(/^(\.\/)+/, "");
  if (path.startsWith("/") || /[?#]/.test(path) || !PICTURE.test(path)) return null;
  const parts = path.split("/");
  if (parts.some((p) => p === ".." || p === "")) return null;
  try {
    return decodeURI(path);
  } catch {
    return null;
  }
}

/** A web address to show as a link instead of loading it. */
export function webLink(src: string | undefined): string | null {
  return src && /^https?:\/\//i.test(src.trim()) ? src.trim() : null;
}
