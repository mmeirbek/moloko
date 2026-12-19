"use client";

import { useTranslations } from "next-intl";
import { useState } from "react";
import { createPortal } from "react-dom";

import { Dialog } from "@/components/ui/dialog";

/** A picture in an answer: a preview that opens full screen on a tap (phone and desktop);
 *  a tap anywhere or Escape closes it. */
export function ZoomImage({ src, alt }: { src: string; alt: string }) {
  const t = useTranslations("chat");
  const [open, setOpen] = useState(false);
  return (
    <>
      <button
        type="button"
        className="my-2 block max-w-full cursor-zoom-in"
        onClick={() => setOpen(true)}
        aria-label={t("openPicture", { name: alt || src })}
      >
        {/* eslint-disable-next-line @next/next/no-img-element -- authenticated same-origin file */}
        <img
          src={src}
          alt={alt}
          loading="lazy"
          className="max-h-80 max-w-full border object-contain"
        />
      </button>
      {/* in a portal: an answer's picture sits inside a <p>, where a <dialog> may not */}
      {open &&
        createPortal(
      <Dialog
        open
        bare
        onClose={() => setOpen(false)}
        className="m-auto max-h-dvh w-auto max-w-[100vw] overflow-hidden bg-transparent max-sm:m-auto max-sm:max-h-dvh max-sm:w-auto max-sm:max-w-[100vw] max-sm:rounded-none max-sm:border-0 max-sm:pb-0 sm:m-auto sm:w-auto sm:rounded-none"
      >
        <button
          type="button"
          className="block cursor-zoom-out"
          onClick={() => setOpen(false)}
          aria-label={t("closePicture")}
        >
          {/* eslint-disable-next-line @next/next/no-img-element -- authenticated same-origin file */}
          <img
            src={src}
            alt={alt}
            className="max-h-[95dvh] max-w-[100vw] object-contain"
          />
        </button>
      </Dialog>,
          document.body,
        )}
    </>
  );
}
