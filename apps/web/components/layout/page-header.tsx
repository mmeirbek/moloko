import { cn } from "@/lib/utils";

/**
 * Every page's title and one line under it: what the page is for. The same size, weight and gap
 * on every page. `descriptionDesktopOnly`: on a phone the description would push the page's main
 * thing (a board) down.
 */
export function PageHeader({ title, description, descriptionDesktopOnly }: { title: string; description?: string; descriptionDesktopOnly?: boolean }) {
  return (
    <div className={cn("flex flex-col gap-1.5", descriptionDesktopOnly ? "mb-4 md:mb-6" : "mb-6")}>
      <h1 className="text-[1.75rem] leading-tight font-bold tracking-tight md:text-3xl">{title}</h1>
      {description && <p className={cn("text-sm text-pretty text-muted-foreground", descriptionDesktopOnly && "max-md:hidden")}>{description}</p>}
    </div>
  );
}
