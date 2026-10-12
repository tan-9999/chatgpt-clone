"use client";

import { useEffect } from "react";
import { useRouter } from "next/navigation";
import { useAuth } from "@/components/AuthProvider";
import { ConversationsProvider } from "@/components/ConversationsProvider";
import { Sidebar } from "@/components/Sidebar";

export default function ChatLayout({
  children,
}: {
  children: React.ReactNode;
}) {
  const { user, loading } = useAuth();
  const router = useRouter();

  useEffect(() => {
    if (!loading && !user) router.replace("/login");
  }, [loading, user, router]);

  if (loading || !user) {
    return (
      <div className="flex h-dvh items-center justify-center text-zinc-500">
        Loading…
      </div>
    );
  }

  return (
    <ConversationsProvider>
      <div className="flex h-dvh">
        <Sidebar />
        <main className="min-w-0 flex-1">{children}</main>
      </div>
    </ConversationsProvider>
  );
}
