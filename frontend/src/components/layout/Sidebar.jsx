import React, { useEffect, useRef, useState } from 'react';
import {
  Layers,
  Upload,
  GitMerge,
  Code2,
  FlaskConical,
  FileText,
  LogOut,
  Menu,
  X,
  User,
  Settings,
  KeyRound,
  ChevronUp,
} from 'lucide-react';

const WORKSPACE_ITEMS = [
  { id: 'upload', label: 'Upload Code', Icon: Upload },
  { id: 'processing', label: 'Pipeline', Icon: GitMerge },
  { id: 'comparison', label: 'Code Comparison', Icon: Code2 },
  { id: 'testing', label: 'Test Results', Icon: FlaskConical },
  { id: 'report', label: 'Migration Report', Icon: FileText },
];

function getInitials(email, name) {
  const source = (name || email || 'LA').trim();
  const parts = source.split(/[\s.@_-]+/).filter(Boolean);
  if (parts.length >= 2) {
    return `${parts[0][0]}${parts[1][0]}`.toUpperCase();
  }
  return source.slice(0, 2).toUpperCase();
}

export function Sidebar({
  activeView = 'upload',
  onSelectView = () => {},
  onOpenProfileTab = () => {},
  user,
  onLogout = () => {},
}) {
  const [mobileOpen, setMobileOpen] = useState(false);
  const [profileMenuOpen, setProfileMenuOpen] = useState(false);
  const menuRef = useRef(null);

  useEffect(() => {
    const handleOutside = (e) => {
      if (menuRef.current && !menuRef.current.contains(e.target)) {
        setProfileMenuOpen(false);
      }
    };
    document.addEventListener('mousedown', handleOutside);
    return () => document.removeEventListener('mousedown', handleOutside);
  }, []);

  const displayName = user?.name || user?.email?.split('@')[0] || 'User';
  const initials = getInitials(user?.email, displayName);

  const openProfile = (tab) => {
    setProfileMenuOpen(false);
    setMobileOpen(false);
    onOpenProfileTab(tab);
    onSelectView('profile');
  };

  const navContent = (
    <div className="flex h-full flex-col justify-between bg-[#09234A] text-white w-64">
      <div>
        {/* Top Brand */}
        <div className="flex items-center gap-3 px-5 py-5 border-b border-white/10">
          <div className="w-9 h-9 rounded-xl bg-[#2563EB] text-white flex items-center justify-center shrink-0 shadow-sm">
            <Layers className="w-5 h-5" />
          </div>
          <div>
            <div className="text-base font-bold tracking-tight text-white">Legacy AI</div>
            <div className="text-[11px] font-medium text-blue-200">COBOL → Java</div>
          </div>
        </div>

        {/* WORKSPACE Section */}
        <div className="px-3 py-5">
          <div className="px-3 mb-2 text-[10px] font-bold uppercase tracking-widest text-blue-200/70">
            WORKSPACE
          </div>
          <nav aria-label="Workspace Navigation" className="space-y-1">
            {WORKSPACE_ITEMS.map(({ id, label, Icon }) => {
              const isActive = activeView === id;
              return (
                <button
                  key={id}
                  type="button"
                  onClick={() => {
                    onSelectView(id);
                    setMobileOpen(false);
                  }}
                  className={`w-full flex items-center gap-3 rounded-xl px-3.5 py-2.5 text-xs font-semibold transition-all duration-200 motion-reduce:transition-none ${
                    isActive
                      ? 'bg-[#2563EB] text-white shadow-sm'
                      : 'text-blue-100/85 hover:bg-white/10 hover:text-white'
                  }`}
                >
                  <Icon className="w-4 h-4 shrink-0" />
                  <span>{label}</span>
                </button>
              );
            })}
          </nav>
        </div>
      </div>

      {/* Bottom User Profile & Dropdown */}
      {user && (
        <div className="relative border-t border-white/10 p-3" ref={menuRef}>
          {profileMenuOpen && (
            <div
              role="menu"
              aria-label="User Profile Menu"
              className="absolute bottom-full left-3 right-3 mb-2 rounded-xl border border-blue-400/25 bg-[#0B2545] shadow-xl p-1.5 space-y-1 z-50"
            >
              <button
                type="button"
                role="menuitem"
                onClick={() => openProfile('info')}
                className="w-full flex items-center gap-2.5 rounded-lg px-3 py-2 text-xs font-semibold text-blue-50 hover:bg-[#2563EB] transition-colors"
              >
                <User className="w-3.5 h-3.5" />
                <span>My Profile</span>
              </button>

              <button
                type="button"
                role="menuitem"
                onClick={() => openProfile('settings')}
                className="w-full flex items-center gap-2.5 rounded-lg px-3 py-2 text-xs font-semibold text-blue-50 hover:bg-[#2563EB] transition-colors"
              >
                <Settings className="w-3.5 h-3.5" />
                <span>Account Settings</span>
              </button>

              <button
                type="button"
                role="menuitem"
                onClick={() => openProfile('security')}
                className="w-full flex items-center gap-2.5 rounded-lg px-3 py-2 text-xs font-semibold text-blue-50 hover:bg-[#2563EB] transition-colors"
              >
                <KeyRound className="w-3.5 h-3.5" />
                <span>Change Password</span>
              </button>

              <div className="border-t border-white/10 my-1" />

              <button
                type="button"
                role="menuitem"
                onClick={() => {
                  setProfileMenuOpen(false);
                  onLogout();
                }}
                className="w-full flex items-center gap-2.5 rounded-lg px-3 py-2 text-xs font-semibold text-rose-200 hover:bg-rose-600 hover:text-white transition-colors"
              >
                <LogOut className="w-3.5 h-3.5" />
                <span>Sign Out</span>
              </button>
            </div>
          )}

          <button
            type="button"
            onClick={() => setProfileMenuOpen((prev) => !prev)}
            aria-expanded={profileMenuOpen}
            aria-label="Open Profile Menu"
            className={`w-full flex items-center justify-between gap-2.5 rounded-xl p-2 text-left transition-colors ${
              activeView === 'profile' || profileMenuOpen
                ? 'bg-white/10'
                : 'hover:bg-white/10'
            }`}
          >
            <div className="flex items-center gap-3 min-w-0">
              <span className="w-9 h-9 rounded-full bg-[#2563EB] text-white text-xs font-bold flex items-center justify-center shrink-0">
                {initials}
              </span>
              <div className="min-w-0">
                <p className="text-xs font-semibold text-white truncate">{displayName}</p>
                <p className="text-[11px] text-blue-200/80 truncate">{user.role}</p>
              </div>
            </div>
            <ChevronUp
              className={`w-4 h-4 text-blue-200/80 shrink-0 transition-transform duration-200 ${
                profileMenuOpen ? 'rotate-180' : ''
              }`}
            />
          </button>
        </div>
      )}
    </div>
  );

  return (
    <>
      <aside className="hidden lg:block shrink-0 sticky top-0 h-screen">
        {navContent}
      </aside>

      <div className="lg:hidden sticky top-0 z-30 flex items-center justify-between bg-[#09234A] text-white px-4 py-3 border-b border-white/10">
        <div className="flex items-center gap-2.5">
          <div className="w-8 h-8 rounded-lg bg-[#2563EB] flex items-center justify-center">
            <Layers className="w-4 h-4" />
          </div>
          <span className="text-sm font-bold">Legacy AI</span>
        </div>
        <button
          type="button"
          aria-label="Toggle Menu"
          onClick={() => setMobileOpen((prev) => !prev)}
          className="p-2 rounded-lg hover:bg-white/10"
        >
          {mobileOpen ? <X className="w-5 h-5" /> : <Menu className="w-5 h-5" />}
        </button>
      </div>

      {mobileOpen && (
        <div className="lg:hidden fixed inset-0 z-40 flex">
          <div className="relative z-50 h-full">{navContent}</div>
          <div
            className="flex-1 bg-black/40"
            onClick={() => setMobileOpen(false)}
          />
        </div>
      )}
    </>
  );
}

export default Sidebar;
