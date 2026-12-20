import { cookies } from "next/headers";
import { getRequestConfig } from "next-intl/server";

import messages from "../messages/ru.json";

import { defaultLocale, isTimeZone, TIMEZONE_COOKIE } from "./config";

export default getRequestConfig(async () => {
  const cookieTimeZone = (await cookies()).get(TIMEZONE_COOKIE)?.value;
  return {
    locale: defaultLocale,
    messages,
    // Dates in the owner's time zone (from the browser), not the server's (UTC in Docker).
    timeZone: isTimeZone(cookieTimeZone) ? cookieTimeZone : "UTC",
  };
});
