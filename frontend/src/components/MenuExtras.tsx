import { Menu } from "@mantine/core";

import { useLogout, useSessionQuery } from "@/api/auth";
import { siblingLabel, siblingUrl } from "@/config/siblingApps";
import { kofiUrl } from "@/utils/format";

import { NightlyStatus } from "./NightlyStatus";
import { useCurrentTicker, useSiblingApps } from "./SiblingApps";

/** What the small-screen menus list under the pages: sibling apps, Feedback, Support. */
export function MenuExtras({
  onFeedback,
  showNightly,
}: {
  onFeedback: () => void;
  showNightly: boolean;
}) {
  const siblings = useSiblingApps();
  const ticker = useCurrentTicker();
  const supportUrl = kofiUrl();
  return (
    <>
      {siblings.length > 0 ? (
        <>
          <Menu.Divider />
          <Menu.Label>{ticker ? `Open ${ticker} in` : "Other apps"}</Menu.Label>
          {siblings.map((key) => (
            <Menu.Item
              key={key}
              component="a"
              href={siblingUrl(key, ticker) ?? undefined}
              data-testid={`mobile-sibling-${key}`}
            >
              {siblingLabel(key)}
            </Menu.Item>
          ))}
        </>
      ) : null}
      <Menu.Divider />
      {showNightly ? <NightlyStatus inline /> : null}
      <Menu.Item onClick={onFeedback} data-testid="mobile-feedback">
        Feedback
      </Menu.Item>
      {supportUrl ? (
        <Menu.Item
          component="a"
          href={supportUrl}
          target="_blank"
          rel="noopener noreferrer"
          c="orange.8"
          data-testid="mobile-support"
        >
          Support on Ko-fi
        </Menu.Item>
      ) : null}
    </>
  );
}

/** Log out, for the phone's More menu: the top bar has no room for the account button. */
export function LogoutMenuItem() {
  const session = useSessionQuery();
  const logout = useLogout();
  if (!session.data?.user || !session.data.auth_required) return null;
  return (
    <Menu.Item
      color="red"
      disabled={logout.isPending}
      onClick={() => logout.mutate()}
      data-testid="mobile-logout"
    >
      {logout.isPending ? "Logging out…" : "Log out"}
    </Menu.Item>
  );
}
