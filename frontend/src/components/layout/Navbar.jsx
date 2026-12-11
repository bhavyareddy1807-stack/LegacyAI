import React, { useEffect, useRef, useState } from 'react';
import { LogOut, Layers, ChevronDown, Building2, Mail, Briefcase, FileCheck2 } from 'lucide-react';
import { Badge } from '../ui/Badge';

const NAV_TABS = [
  { id: 'home', label: 'Home', view: 'upload' },
  { id: 'upload', label: 'Upload Code', view: 'upload' },
  { id: 'comparison', label: 'Code Comparison', view: 'comparison' },
  { id: 'testing', label: 'Test Results', view: 'testing' },
  { id: 'report', label: 'Migration Report', view: 'report' },
];

function getInitials(email, name) {
  const source = (name || email || 'LA').trim();
  const parts = source.split(/[\s.@_-]+/).filter(Boolean);
  if (parts.length >= 2) {
    return `${parts[0][0]}${parts[1][0]}`.toUpperCase();
  }
  return source.slice(0, 2).toUpperCase();
}

export default function Navbar({
  activeTab = 'upload',
  onSelectTab = () => {},
  user,
  onUpdateUser = () => {},
  sessionFileCount = 0,
  onLogout,
}) {
  const [profileOpen, setProfileOpen] = useState(false);
  const [isEditingName, setIsEditingName] = useState(false);
  const [draftName, setDraftName] = useState(user?.name || '');
  const popoverRef = useRef(null);

  useEffect(() => {
    setDraftName(user?.name || '');
  }, [user?.name]);

  useEffect(() => {
    const handleOutsideClick = (event) => {
      if (popoverRef.current && !popoverRef.current.contains(event.target)) {
        setProfileOpen(false);
        setIsEditingName(false);
      }
    };
    document.addEventListener('mousedown', handleOutsideClick);
    return () => document.removeEventListener('mousedown', handleOutsideClick);
  }, []);

  const displayName = user?.name || user?.email?.split('@')[0] || 'Engineer';
  const initials = getInitials(user?.email, displayName);

  const handleSaveName = () => {
    const trimmed = draftName.trim();
    if (trimmed) {
      onUpdateUser({ ...user, name: trimmed });
    }
    setIsEditingName(false);
  };

  return (
    <header className="sticky top-0 z-30 bg-white border-b border-[#DBEAFE] shadow-sm shadow-blue-900/5">
      <div className="max-w-7xl mx-auto px-4 sm:px-6 lg:px-8 py-2.5 flex items-center justify-between gap-4">
        {/* Left: Legacy AI + COBOL -> Java + Tagline underneath */}
        <div className="flex items-center gap-3 shrink-0">
          <div className="w-10 h-10 rounded-xl bg-gradient-to-br from-[#1E3A8A] to-[#2563EB] text-white flex items-center justify-center shadow-sm">
            <Layers className="w-5 h-5" />
          </div>
          <div>
            <div className="flex items-center gap-2">
              <span className="text-lg font-bold tracking-tight text-[#0F172A]">
                Legacy AI
              </span>
              <Badge variant="info">COBOL → Java</Badge>
            </div>
            <p className="text-xs font-medium text-blue-700 leading-tight">
              Turning Legacy Complexity into Modern Simplicity.
            </p>
          </div>
        </div>

        {/* Center: Mid-Blue Navigation Tabs */}
        <nav aria-label="Primary Navigation" className="hidden lg:flex items-center gap-1.5">
          {NAV_TABS.map((tab) => {
            const isActive = activeTab === tab.id;
            return (
              <button
                key={tab.id}
                type="button"
                onClick={() => onSelectTab(tab.id, tab.view)}
                className={
                  isActive
                    ? 'bg-blue-600 text-white shadow-sm font-semibold rounded-lg px-3.5 py-2 text-xs transition'
                    : 'bg-blue-100 text-blue-800 hover:bg-blue-200 font-medium rounded-lg px-3.5 py-2 text-xs transition'
                }
              >
                {tab.label}
              </button>
            );
          })}
        </nav>

        {/* Right: User Profile Avatar Button & Popover Card */}
        {user && (
          <div className="relative shrink-0" ref={popoverRef}>
            <button
              type="button"
              onClick={() => setProfileOpen((prev) => !prev)}
              aria-expanded={profileOpen}
              aria-label="Open User Profile"
              className="inline-flex items-center gap-2.5 rounded-xl border border-[#DBEAFE] bg-[#F0F6FF]/70 hover:bg-blue-100/70 px-2.5 py-1.5 transition"
            >
              <span className="w-8 h-8 rounded-full bg-[#2563EB] text-white text-xs font-bold flex items-center justify-center shadow-sm">
                {initials}
              </span>
              <span className="hidden sm:inline text-xs font-semibold text-[#0F172A]">
                {displayName}
              </span>
              <ChevronDown className="w-3.5 h-3.5 text-[#475569]" />
            </button>

            {profileOpen && (
              <div
                role="dialog"
                aria-label="Personal Profile"
                className="absolute right-0 mt-2 w-80 rounded-2xl border border-[#DBEAFE] bg-white shadow-xl shadow-blue-900/10 p-4 z-50 space-y-4"
              >
                {/* Header: Avatar, Full Name, Active Workspace Badge */}
                <div className="flex items-start gap-3 pb-3 border-b border-[#DBEAFE]">
                  <span className="w-11 h-11 rounded-full bg-gradient-to-br from-[#1E3A8A] to-[#2563EB] text-white text-sm font-bold flex items-center justify-center shrink-0">
                    {initials}
                  </span>
                  <div className="flex-1 min-w-0">
                    {isEditingName ? (
                      <div className="flex items-center gap-1.5">
                        <input
                          type="text"
                          value={draftName}
                          onChange={(e) => setDraftName(e.target.value)}
                          onKeyDown={(e) => {
                            if (e.key === 'Enter') handleSaveName();
                          }}
                          className="w-full rounded-lg border border-blue-300 px-2 py-1 text-xs text-[#0F172A] focus:outline-none focus:border-blue-600"
                        />
                        <button
                          type="button"
                          onClick={handleSaveName}
                          className="rounded-lg bg-blue-600 px-2 py-1 text-[11px] font-semibold text-white hover:bg-blue-700"
                        >
                          Save
                        </button>
                      </div>
                    ) : (
                      <div className="flex items-center justify-between gap-2">
                        <p className="text-sm font-bold text-[#0F172A] truncate">
                          {displayName}
                        </p>
                        <button
                          type="button"
                          onClick={() => setIsEditingName(true)}
                          className="text-[11px] font-semibold text-blue-600 hover:underline"
                        >
                          Edit
                        </button>
                      </div>
                    )}
                    <div className="mt-1">
                      <Badge variant="success">Active Workspace</Badge>
                    </div>
                  </div>
                </div>

                {/* Details */}
                <div className="space-y-2.5 text-xs">
                  <div className="flex items-center gap-2.5 text-[#475569]">
                    <Mail className="w-3.5 h-3.5 text-[#2563EB] shrink-0" />
                    <div className="min-w-0">
                      <span className="block text-[10px] uppercase tracking-wider text-slate-400">
                        Work Email
                      </span>
                      <span className="font-medium text-[#0F172A] break-all">
                        {user.email}
                      </span>
                    </div>
                  </div>

                  <div className="flex items-center gap-2.5 text-[#475569]">
                    <Briefcase className="w-3.5 h-3.5 text-[#2563EB] shrink-0" />
                    <div>
                      <span className="block text-[10px] uppercase tracking-wider text-slate-400">
                        Workspace Role
                      </span>
                      <span className="font-medium text-[#0F172A]">{user.role}</span>
                    </div>
                  </div>

                  <div className="flex items-center gap-2.5 text-[#475569]">
                    <Building2 className="w-3.5 h-3.5 text-[#2563EB] shrink-0" />
                    <div>
                      <span className="block text-[10px] uppercase tracking-wider text-slate-400">
                        Organization
                      </span>
                      <span className="font-medium text-[#0F172A]">
                        Legacy AI Enterprise Workspace
                      </span>
                    </div>
                  </div>

                  <div className="flex items-center gap-2.5 text-[#475569]">
                    <FileCheck2 className="w-3.5 h-3.5 text-[#2563EB] shrink-0" />
                    <div>
                      <span className="block text-[10px] uppercase tracking-wider text-slate-400">
                        Session Summary
                      </span>
                      <span className="font-medium text-[#0F172A]">
                        {sessionFileCount} file{sessionFileCount === 1 ? '' : 's'} uploaded / migrated
                      </span>
                    </div>
                  </div>
                </div>

                {/* Sign Out */}
                <div className="pt-2 border-t border-[#DBEAFE]">
                  <button
                    type="button"
                    onClick={() => {
                      setProfileOpen(false);
                      onLogout?.();
                    }}
                    className="w-full inline-flex items-center justify-center gap-2 rounded-xl border border-rose-200 bg-rose-50 hover:bg-rose-100 px-3 py-2 text-xs font-semibold text-rose-700 transition"
                  >
                    <LogOut className="w-3.5 h-3.5" />
                    Sign Out
                  </button>
                </div>
              </div>
            )}
          </div>
        )}
      </div>

      {/* Mobile Nav Strip */}
      <nav
        aria-label="Mobile Navigation"
        className="flex lg:hidden items-center gap-1.5 overflow-x-auto px-4 py-2 border-t border-[#DBEAFE] bg-[#F0F6FF]"
      >
        {NAV_TABS.map((tab) => {
          const isActive = activeTab === tab.id;
          return (
            <button
              key={tab.id}
              type="button"
              onClick={() => onSelectTab(tab.id, tab.view)}
              className={
                isActive
                  ? 'bg-blue-600 text-white shadow-sm font-semibold rounded-lg px-3.5 py-1.5 text-xs whitespace-nowrap'
                  : 'bg-blue-100 text-blue-800 hover:bg-blue-200 font-medium rounded-lg px-3.5 py-1.5 text-xs whitespace-nowrap'
              }
            >
              {tab.label}
            </button>
          );
        })}
      </nav>
    </header>
  );
}
