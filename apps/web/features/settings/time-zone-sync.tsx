"use client";

import { useQuery, useQueryClient } from "@tanstack/react-query";
import { useEffect, useRef } from "react";

import { getOutreach, outreachKeys, saveOutreach } from "@/lib/api/outreach";

import { browserZone, zoneToAdopt } from "./time-zone";

/** On opening the app: a server still on the default UTC takes this device's time zone. */
export function TimeZoneSync() {
  const queryClient = useQueryClient();
  const outreach = useQuery({ queryKey: outreachKeys.all, queryFn: ({ signal }) => getOutreach(signal) });
  const done = useRef(false);
  const settings = outreach.data?.settings;
  useEffect(() => {
    if (!settings || done.current) return;
    done.current = true;
    const zone = zoneToAdopt(settings, browserZone());
    if (!zone) return;
    saveOutreach({ ...settings, timezone: zone })
      .then((out) => queryClient.setQueryData(outreachKeys.all, out))
      .catch(() => {
        /* not fatal: Settings still shows the zone and the owner can set it */
      });
  }, [settings, queryClient]);
  return null;
}
