import { Navigate, useLocation } from "react-router-dom";

export function SenateRedirect() {
  const { search, hash } = useLocation();
  const params = new URLSearchParams(search);
  params.set("chamber", "senate");
  return <Navigate replace to={{ pathname: "/", search: `?${params}`, hash }} />;
}
