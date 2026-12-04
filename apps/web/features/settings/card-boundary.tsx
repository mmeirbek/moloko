"use client";

import { catchError, type ErrorInfo } from "next/error";
import { useTranslations } from "next-intl";

import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";

function CardFailed(_props: object, { retry }: ErrorInfo) {
  return <CardFailedView retry={retry} />;
}

function CardFailedView({ retry }: { retry: () => void }) {
  const t = useTranslations("errorPage");
  return (
    <Card role="alert">
      <CardHeader>
        <CardTitle>{t("card.title")}</CardTitle>
        <CardDescription>{t("card.hint")}</CardDescription>
      </CardHeader>
      <CardContent>
        <Button variant="outline" onClick={retry}>
          {t("retry")}
        </Button>
      </CardContent>
    </Card>
  );
}

/** One settings card that throws shows «не загрузилась» in its place; the rest of the page stays. */
export const CardBoundary = catchError(CardFailed);
