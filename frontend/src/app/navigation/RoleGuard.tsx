import { useQuery } from "@tanstack/react-query";
import { Navigate, useParams } from "react-router-dom";
import type { ReactNode } from "react";
import { api, useAuth, RequestError, type Role } from "../../services/session";
import { Loading } from "../../components/ui";
import { PageFailure } from "../../components/ui/404";
import matrix from "./screens.json";
export const screens = matrix;
export type Screen = (typeof matrix)[number];
export const permitted = (screen: Screen, role: Role) => screen.roles.includes(role);

export function RoleGuard({ screen, children }: { screen: Screen; children: ReactNode }) {
  const { user, pending, failed } = useAuth();
  const { id } = useParams();
  const denied = user && !permitted(screen, user.role);
  const check = useQuery({
    queryKey: ["screen", user?.id, screen.number, id],
    enabled: !!id && screen.number !== 17 && !!user && !denied,
    queryFn: () => api("/screens/" + screen.number + "?object_id=" + encodeURIComponent(id!)),
    retry: false,
    gcTime: 0,
  });
  if (pending) return <Loading />;
  if (failed)
    return (
      <PageFailure
        retry={() => window.location.reload()}
        message="Couldn’t restore your session."
      />
    );
  if (denied) return <Navigate to="/403" replace />;
  if (!user && ![1, 2, 3, 17].includes(screen.number)) return <Navigate to="/login" replace />;
  if (check.isLoading) return <Loading />;
  if (check.isError)
    return check.error instanceof RequestError && [403, 404, 422].includes(check.error.status) ? (
      <Navigate to="/403" replace />
    ) : (
      <PageFailure error={check.error} retry={check.refetch} />
    );
  return <>{children}</>;
}
