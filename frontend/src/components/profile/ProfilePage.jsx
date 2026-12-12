import React, { useEffect, useState } from 'react';
import {
  User,
  Shield,
  Activity,
  CheckCircle2,
  Save,
  Lock,
  Bell,
  Settings,
} from 'lucide-react';
import { Card } from '../ui/Card';
import { Badge } from '../ui/Badge';
import { Button } from '../ui/Button';

const PROFILE_TABS = [
  { id: 'info', label: 'Profile Information', Icon: User },
  { id: 'settings', label: 'Account Settings', Icon: Settings },
  { id: 'security', label: 'Security', Icon: Shield },
  { id: 'activity', label: 'Activity & Usage', Icon: Activity },
];

function getInitials(email, name) {
  const source = (name || email || 'LA').trim();
  const parts = source.split(/[\s.@_-]+/).filter(Boolean);
  if (parts.length >= 2) {
    return `${parts[0][0]}${parts[1][0]}`.toUpperCase();
  }
  return source.slice(0, 2).toUpperCase();
}

export function ProfilePage({
  user,
  initialTab = 'info',
  onUpdateUser = () => {},
  history = [],
  onSelectHistoryRun = () => {},
}) {
  const [activeTab, setActiveTab] = useState(initialTab);
  const [isEditing, setIsEditing] = useState(false);
  const [name, setName] = useState(user?.name || '');
  const [jobTitle, setJobTitle] = useState(user?.jobTitle || user?.role || '');
  const [department, setDepartment] = useState(user?.department || 'Application Modernization');
  const [migrationAlerts, setMigrationAlerts] = useState(
    user?.notifications?.migrationAlerts ?? true
  );
  const [equivalenceSummary, setEquivalenceSummary] = useState(
    user?.notifications?.equivalenceSummary ?? true
  );
  const [profileSavedMsg, setProfileSavedMsg] = useState('');

  const [newPassword, setNewPassword] = useState('');
  const [confirmPassword, setConfirmPassword] = useState('');
  const [securityMsg, setSecurityMsg] = useState({ type: '', text: '' });

  useEffect(() => {
    setActiveTab(initialTab);
  }, [initialTab]);

  if (!user) return null;

  const initials = getInitials(user.email, user.name);
  const memberSince = user.memberSince || user.authenticatedAt;

  const handleSaveProfile = (e) => {
    e.preventDefault();
    const updated = {
      ...user,
      name: name.trim() || user.name,
      jobTitle: jobTitle.trim() || user.role,
      department: department.trim() || 'Application Modernization',
      notifications: {
        migrationAlerts,
        equivalenceSummary,
      },
    };
    onUpdateUser(updated);
    setIsEditing(false);
    setProfileSavedMsg('Profile updated.');
    setTimeout(() => setProfileSavedMsg(''), 2500);
  };

  const handleChangePassword = (e) => {
    e.preventDefault();
    setSecurityMsg({ type: '', text: '' });

    if (newPassword.length < 8) {
      setSecurityMsg({
        type: 'error',
        text: 'New password must be at least 8 characters long.',
      });
      return;
    }
    if (newPassword !== confirmPassword) {
      setSecurityMsg({
        type: 'error',
        text: 'Password confirmation does not match.',
      });
      return;
    }

    onUpdateUser({
      ...user,
      passwordUpdatedAt: new Date().toISOString(),
    });
    setNewPassword('');
    setConfirmPassword('');
    setSecurityMsg({
      type: 'success',
      text: 'Session security credentials updated.',
    });
  };

  return (
    <div className="space-y-8 max-w-5xl mx-auto">
      <div>
        <h1 className="text-2xl font-bold text-[#0F172A]">My Profile</h1>
        <p className="mt-1 text-sm text-[#475569]">
          Manage your authenticated workspace profile, account settings, security, and migration activity.
        </p>
      </div>

      {/* Profile Header */}
      <Card>
        <div className="flex flex-wrap items-center justify-between gap-6">
          <div className="flex items-center gap-4">
            <div className="w-16 h-16 rounded-2xl bg-[#2563EB] text-white text-xl font-bold flex items-center justify-center shadow-sm">
              {initials}
            </div>
            <div className="space-y-1">
              <div className="flex flex-wrap items-center gap-2">
                <h2 className="text-lg font-bold text-[#0F172A]">{user.name}</h2>
                <Badge variant="success">Active</Badge>
              </div>
              <p className="text-sm text-[#475569]">{user.email}</p>
              <p className="text-xs font-medium text-[#2563EB]">
                {user.role} • {user.accessLevel || 'Standard'} Access
              </p>
            </div>
          </div>

          <div className="text-xs text-[#475569] space-y-1">
            <div>
              Member Since:{' '}
              <span className="font-semibold text-[#0F172A]">
                {memberSince ? new Date(memberSince).toLocaleDateString() : 'Active Session'}
              </span>
            </div>
            <div>
              Workspace:{' '}
              <span className="font-semibold text-[#0F172A]">
                {user.workspace || 'Legacy AI Enterprise Workspace'}
              </span>
            </div>
          </div>
        </div>
      </Card>

      {/* Profile Navigation Tabs */}
      <div className="flex flex-wrap gap-2 border-b border-[#DBEAFE] pb-3">
        {PROFILE_TABS.map(({ id, label, Icon }) => {
          const isActive = activeTab === id;
          return (
            <button
              key={id}
              type="button"
              onClick={() => setActiveTab(id)}
              className={`inline-flex items-center gap-2 rounded-xl px-4 py-2 text-xs font-semibold transition-colors ${
                isActive
                  ? 'bg-[#2563EB] text-white shadow-sm'
                  : 'bg-white border border-[#DBEAFE] text-[#475569] hover:text-[#0F172A] hover:bg-[#EAF3FF]'
              }`}
            >
              <Icon className="w-3.5 h-3.5" />
              <span>{label}</span>
            </button>
          );
        })}
      </div>

      {/* Tab 1: Profile Information */}
      {activeTab === 'info' && (
        <Card
          title="Profile Information"
          subtitle="Authenticated user account details"
          action={
            <Button
              type="button"
              variant="secondary"
              onClick={() => setIsEditing((prev) => !prev)}
              className="text-xs py-1.5 px-3"
            >
              {isEditing ? 'Cancel Edit' : 'Edit Profile'}
            </Button>
          }
        >
          {isEditing ? (
            <form onSubmit={handleSaveProfile} className="space-y-4 max-w-xl">
              <div>
                <label className="block text-xs font-semibold text-[#0F172A] mb-1">
                  Full Name
                </label>
                <input
                  type="text"
                  value={name}
                  onChange={(e) => setName(e.target.value)}
                  className="w-full rounded-xl border border-[#DBEAFE] bg-white px-3.5 py-2 text-sm text-[#0F172A] focus:border-[#2563EB] focus:outline-none"
                />
              </div>
              <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
                <div>
                  <label className="block text-xs font-semibold text-[#0F172A] mb-1">
                    Job Title
                  </label>
                  <input
                    type="text"
                    value={jobTitle}
                    onChange={(e) => setJobTitle(e.target.value)}
                    className="w-full rounded-xl border border-[#DBEAFE] bg-white px-3.5 py-2 text-sm text-[#0F172A] focus:border-[#2563EB] focus:outline-none"
                  />
                </div>
                <div>
                  <label className="block text-xs font-semibold text-[#0F172A] mb-1">
                    Department
                  </label>
                  <input
                    type="text"
                    value={department}
                    onChange={(e) => setDepartment(e.target.value)}
                    className="w-full rounded-xl border border-[#DBEAFE] bg-white px-3.5 py-2 text-sm text-[#0F172A] focus:border-[#2563EB] focus:outline-none"
                  />
                </div>
              </div>
              <Button type="submit" variant="primary">
                <Save className="w-4 h-4" />
                Save Changes
              </Button>
            </form>
          ) : (
            <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-3 gap-4 text-xs">
              <div className="rounded-xl border border-[#DBEAFE] bg-[#F0F6FF]/60 p-4">
                <span className="block text-[#475569]">Full Name</span>
                <span className="mt-1 block text-sm font-semibold text-[#0F172A]">{user.name}</span>
              </div>
              <div className="rounded-xl border border-[#DBEAFE] bg-[#F0F6FF]/60 p-4">
                <span className="block text-[#475569]">Work Email</span>
                <span className="mt-1 block text-sm font-semibold text-[#0F172A]">{user.email}</span>
              </div>
              <div className="rounded-xl border border-[#DBEAFE] bg-[#F0F6FF]/60 p-4">
                <span className="block text-[#475569]">Workspace Role</span>
                <span className="mt-1 block text-sm font-semibold text-[#0F172A]">{user.role}</span>
              </div>
              <div className="rounded-xl border border-[#DBEAFE] bg-[#F0F6FF]/60 p-4">
                <span className="block text-[#475569]">Access Level</span>
                <span className="mt-1 block text-sm font-semibold text-[#0F172A]">
                  {user.accessLevel || 'Standard'}
                </span>
              </div>
              <div className="rounded-xl border border-[#DBEAFE] bg-[#F0F6FF]/60 p-4">
                <span className="block text-[#475569]">Associated Workspace</span>
                <span className="mt-1 block text-sm font-semibold text-[#0F172A]">
                  {user.workspace || 'Legacy AI Enterprise Workspace'}
                </span>
              </div>
              <div className="rounded-xl border border-[#DBEAFE] bg-[#F0F6FF]/60 p-4">
                <span className="block text-[#475569]">Account Created</span>
                <span className="mt-1 block text-sm font-semibold text-[#0F172A]">
                  {memberSince ? new Date(memberSince).toLocaleString() : 'Active Session'}
                </span>
              </div>
            </div>
          )}
          {profileSavedMsg && (
            <p className="mt-3 inline-flex items-center gap-1.5 text-xs font-semibold text-emerald-700">
              <CheckCircle2 className="w-3.5 h-3.5" />
              {profileSavedMsg}
            </p>
          )}
        </Card>
      )}

      {/* Tab 2: Account Settings */}
      {activeTab === 'settings' && (
        <Card title="Account Settings" subtitle="Workspace notification and report preferences">
          <form onSubmit={handleSaveProfile} className="space-y-4 max-w-xl">
            <div className="flex items-center gap-1.5 text-xs font-semibold text-[#0F172A]">
              <Bell className="w-3.5 h-3.5 text-[#2563EB]" />
              <span>Notification Preferences</span>
            </div>
            <label className="flex items-center gap-2.5 text-xs text-[#475569] cursor-pointer">
              <input
                type="checkbox"
                checked={migrationAlerts}
                onChange={(e) => setMigrationAlerts(e.target.checked)}
                className="rounded border-[#DBEAFE] text-[#2563EB]"
              />
              <span>Highlight unsupported COBOL construct warnings during pipeline execution</span>
            </label>
            <label className="flex items-center gap-2.5 text-xs text-[#475569] cursor-pointer">
              <input
                type="checkbox"
                checked={equivalenceSummary}
                onChange={(e) => setEquivalenceSummary(e.target.checked)}
                className="rounded border-[#DBEAFE] text-[#2563EB]"
              />
              <span>Include equivalence summary in exported migration reports</span>
            </label>
            <div className="flex items-center gap-3 pt-2">
              <Button type="submit" variant="primary">
                <Save className="w-4 h-4" />
                Save Settings
              </Button>
              {profileSavedMsg && (
                <span className="inline-flex items-center gap-1 text-xs font-semibold text-emerald-700">
                  <CheckCircle2 className="w-3.5 h-3.5" />
                  {profileSavedMsg}
                </span>
              )}
            </div>
          </form>
        </Card>
      )}

      {/* Tab 3: Security */}
      {activeTab === 'security' && (
        <Card title="Security" subtitle="Session security and password controls">
          <form onSubmit={handleChangePassword} className="space-y-4 max-w-xl">
            <div className="rounded-xl border border-[#DBEAFE] bg-[#F0F6FF]/60 p-3 text-xs text-[#475569] space-y-1">
              <div className="font-semibold text-[#0F172A]">Active Session Security</div>
              <div>
                Signed in at:{' '}
                <span className="font-mono text-[#0F172A]">
                  {user.authenticatedAt ? new Date(user.authenticatedAt).toLocaleString() : 'Current Session'}
                </span>
              </div>
              {user.passwordUpdatedAt && (
                <div>
                  Password updated:{' '}
                  <span className="font-mono text-[#0F172A]">
                    {new Date(user.passwordUpdatedAt).toLocaleString()}
                  </span>
                </div>
              )}
            </div>

            <div>
              <label className="block text-xs font-semibold text-[#0F172A] mb-1">
                New Password
              </label>
              <input
                type="password"
                value={newPassword}
                onChange={(e) => setNewPassword(e.target.value)}
                placeholder="Minimum 8 characters"
                className="w-full rounded-xl border border-[#DBEAFE] bg-white px-3.5 py-2 text-sm text-[#0F172A] focus:border-[#2563EB] focus:outline-none"
              />
            </div>

            <div>
              <label className="block text-xs font-semibold text-[#0F172A] mb-1">
                Confirm New Password
              </label>
              <input
                type="password"
                value={confirmPassword}
                onChange={(e) => setConfirmPassword(e.target.value)}
                placeholder="Re-enter new password"
                className="w-full rounded-xl border border-[#DBEAFE] bg-white px-3.5 py-2 text-sm text-[#0F172A] focus:border-[#2563EB] focus:outline-none"
              />
            </div>

            {securityMsg.text && (
              <p
                className={`text-xs font-medium ${
                  securityMsg.type === 'error' ? 'text-rose-700' : 'text-emerald-700'
                }`}
              >
                {securityMsg.text}
              </p>
            )}

            <Button type="submit" variant="secondary">
              <Lock className="w-4 h-4" />
              Change Password
            </Button>
          </form>
        </Card>
      )}

      {/* Tab 4: Activity & Usage */}
      {activeTab === 'activity' && (
        <Card
          title="Activity & Usage"
          subtitle="Recent migration sessions recorded in this workspace"
          action={
            <Badge variant="info">
              {history.length} Session{history.length === 1 ? '' : 's'}
            </Badge>
          }
        >
          {history.length === 0 ? (
            <p className="text-xs text-[#475569]">
              No migration sessions recorded yet. Upload COBOL code to start your first session.
            </p>
          ) : (
            <div className="overflow-x-auto rounded-xl border border-[#DBEAFE]">
              <table className="w-full text-left text-xs">
                <thead>
                  <tr className="border-b border-[#DBEAFE] bg-[#F0F6FF] text-[#0F172A]">
                    <th className="px-4 py-2.5 font-semibold">Timestamp</th>
                    <th className="px-4 py-2.5 font-semibold">COBOL Source</th>
                    <th className="px-4 py-2.5 font-semibold">Generated Java</th>
                    <th className="px-4 py-2.5 text-right font-semibold">Action</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-[#DBEAFE] bg-white">
                  {history.slice(0, 8).map((item) => (
                    <tr key={item.id} className="hover:bg-[#F0F6FF]/60">
                      <td className="px-4 py-2.5 text-[#475569]">
                        {new Date(item.timestamp).toLocaleString()}
                      </td>
                      <td className="px-4 py-2.5 font-mono font-semibold text-[#0F172A]">
                        {item.cobolFileName}
                      </td>
                      <td className="px-4 py-2.5 font-mono text-[#0F172A]">
                        {item.javaFileName}
                      </td>
                      <td className="px-4 py-2.5 text-right">
                        <button
                          type="button"
                          onClick={() => onSelectHistoryRun(item.id)}
                          className="text-xs font-semibold text-[#2563EB] hover:underline"
                        >
                          View Report
                        </button>
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
        </Card>
      )}
    </div>
  );
}

export default ProfilePage;
