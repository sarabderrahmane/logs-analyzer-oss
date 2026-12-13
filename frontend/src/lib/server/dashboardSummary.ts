import { cache } from "react";

import { getDashboardSummary } from "@/lib/api";

export const getCachedDashboardSummary = cache(getDashboardSummary);
