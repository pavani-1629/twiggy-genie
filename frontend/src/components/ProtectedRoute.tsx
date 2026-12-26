import React from "react";
import { Navigate, useLocation } from "react-router-dom";
import { Loader2 } from "lucide-react";
import { useAuth } from "../context/AuthContext";
import { BrandMarkIcon } from "./BrandLogo";

export function ProtectedRoute({ children }: { children: React.ReactNode }) {
  const { user, loading } = useAuth();
  const location = useLocation();

  if (loading) {
    return (
      <div className="flex min-h-screen flex-col items-center justify-center gap-3 bg-[#F7F4FF]">
        <BrandMarkIcon size={48} variant="light" />
        <div className="inline-flex items-center gap-2 text-sm font-medium text-[#6F668E]">
          <Loader2 className="h-4 w-4 animate-spin text-[#7055C7]" />
          Loading your dining table…
        </div>
      </div>
    );
  }

  if (!user) {
    return <Navigate to="/login" replace state={{ from: location.pathname }} />;
  }

  return <>{children}</>;
}
