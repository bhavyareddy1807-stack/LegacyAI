import React, { useState } from "react";
import {
    Mail,
    Lock,
    ShieldCheck,
    ChevronDown,
    AlertCircle,
} from "lucide-react";

const WORKSPACE_ROLES = [
    "Lead Modernization Engineer",
    "Developer",
    "Code Reviewer",
    "QA Engineer",
    "Other",
];

export function LoginDashboard({ onLogin, onSuccess, onAuthenticated }) {
    const [email, setEmail] = useState("engineer@legacyai.dev");
    const [password, setPassword] = useState("••••••••••••");
    const [role, setRole] = useState("Lead Modernization Engineer");
    const [error, setError] = useState("");
    const [isSubmitting, setIsSubmitting] = useState(false);

    const handleSubmit = async (e) => {
        e.preventDefault();
        setError("");

        if (!email.trim() || !password.trim()) {
            setError("Please enter both your work email and password.");
            return;
        }

        setIsSubmitting(true);
        try {
            const namePart = email.trim().split("@")[0] || "Engineer";
            const displayName = namePart
                .split(/[._-]+/)
                .filter(Boolean)
                .map((p) => p.charAt(0).toUpperCase() + p.slice(1))
                .join(" ");
            const userSession = {
                name: displayName || "Engineer",
                email: email.trim(),
                role,
                authenticatedAt: new Date().toISOString(),
            };

            localStorage.setItem("legacyai_user", JSON.stringify(userSession));

            if (typeof onLogin === "function") {
                await onLogin(userSession);
            } else if (typeof onSuccess === "function") {
                await onSuccess(userSession);
            } else if (typeof onAuthenticated === "function") {
                await onAuthenticated(userSession);
            }
        } catch (err) {
            setError(err?.message || "Unable to sign in. Please check your credentials.");
        } finally {
            setIsSubmitting(false);
        }
    };

    return (
        <div className="min-h-screen bg-[#F0F6FF] flex flex-col justify-between px-4 py-8 sm:px-6 lg:px-8">
            <div className="flex-1 flex items-center justify-center">
                <div className="w-full max-w-4xl bg-white rounded-2xl shadow-lg shadow-blue-900/10 border border-[#DBEAFE] overflow-hidden grid grid-cols-1 md:grid-cols-12">

                    {/* Left Blue Brand Panel */}
                    <div className="md:col-span-5 bg-gradient-to-br from-[#1E3A8A] to-[#1D4ED8] text-white p-8 sm:p-10 flex flex-col justify-center">
                        <div>
                            <h1 className="text-3xl font-bold tracking-tight text-white">
                                Legacy AI
                            </h1>
                            <p className="mt-3 text-base font-medium text-blue-100">
                                Turning Legacy Complexity into Modern Simplicity.
                            </p>
                            <p className="mt-4 text-sm leading-relaxed text-blue-100/90">
                                Transform COBOL applications into modern Java applications while preserving original business logic.
                            </p>
                        </div>
                    </div>

                    {/* Right White Login Panel */}
                    <div className="md:col-span-7 bg-white p-8 sm:p-10 flex flex-col justify-center">
                        <div className="max-w-md w-full mx-auto">
                            <h2 className="text-2xl font-bold text-[#0F172A]">
                                Welcome back
                            </h2>
                            <p className="mt-1.5 text-sm text-[#475569]">
                                Sign in to access your Legacy AI workspace.
                            </p>

                            {error && (
                                <div className="mt-5 flex items-center gap-2.5 rounded-xl border border-rose-200 bg-rose-50 px-3.5 py-2.5 text-xs font-medium text-rose-700">
                                    <AlertCircle className="w-4 h-4 shrink-0" />
                                    <span>{error}</span>
                                </div>
                            )}

                            <form onSubmit={handleSubmit} className="mt-7 space-y-5">
                                {/* Work Email */}
                                <div>
                                    <label
                                        htmlFor="work-email"
                                        className="block text-xs font-semibold uppercase tracking-wider text-[#0F172A] mb-2"
                                    >
                                        Work Email
                                    </label>
                                    <div className="relative">
                                        <Mail className="w-4 h-4 text-[#475569] absolute left-3.5 top-1/2 -translate-y-1/2 pointer-events-none" />
                                        <input
                                            id="work-email"
                                            type="email"
                                            required
                                            value={email}
                                            onChange={(e) => setEmail(e.target.value)}
                                            placeholder="name@company.com"
                                            className="w-full pl-10 pr-4 py-2.5 text-sm text-[#0F172A] bg-white border border-[#DBEAFE] rounded-xl focus:outline-none focus:ring-2 focus:ring-[#2563EB]/25 focus:border-[#2563EB] transition"
                                        />
                                    </div>
                                </div>

                                {/* Password */}
                                <div>
                                    <label
                                        htmlFor="password"
                                        className="block text-xs font-semibold uppercase tracking-wider text-[#0F172A] mb-2"
                                    >
                                        Password
                                    </label>
                                    <div className="relative">
                                        <Lock className="w-4 h-4 text-[#475569] absolute left-3.5 top-1/2 -translate-y-1/2 pointer-events-none" />
                                        <input
                                            id="password"
                                            type="password"
                                            required
                                            value={password}
                                            onChange={(e) => setPassword(e.target.value)}
                                            placeholder="Enter your password"
                                            className="w-full pl-10 pr-4 py-2.5 text-sm text-[#0F172A] bg-white border border-[#DBEAFE] rounded-xl focus:outline-none focus:ring-2 focus:ring-[#2563EB]/25 focus:border-[#2563EB] transition"
                                        />
                                    </div>
                                </div>

                                {/* Workspace Role */}
                                <div>
                                    <label
                                        htmlFor="workspace-role"
                                        className="block text-xs font-semibold uppercase tracking-wider text-[#0F172A] mb-2"
                                    >
                                        Workspace Role
                                    </label>
                                    <div className="relative">
                                        <select
                                            id="workspace-role"
                                            value={role}
                                            onChange={(e) => setRole(e.target.value)}
                                            className="w-full appearance-none px-3.5 py-2.5 pr-10 text-sm text-[#0F172A] bg-white border border-[#DBEAFE] rounded-xl focus:outline-none focus:ring-2 focus:ring-[#2563EB]/25 focus:border-[#2563EB] transition"
                                        >
                                            {WORKSPACE_ROLES.map((roleOption) => (
                                                <option key={roleOption} value={roleOption}>
                                                    {roleOption}
                                                </option>
                                            ))}
                                        </select>
                                        <ChevronDown className="w-4 h-4 text-[#475569] absolute right-3.5 top-1/2 -translate-y-1/2 pointer-events-none" />
                                    </div>
                                </div>

                                {/* Login Button */}
                                <div className="pt-1">
                                    <button
                                        type="submit"
                                        disabled={isSubmitting}
                                        className="w-full inline-flex items-center justify-center gap-2 bg-[#2563EB] hover:bg-[#1D4ED8] disabled:opacity-60 text-white text-sm font-semibold py-3 px-4 rounded-xl shadow-sm transition-all duration-150 cursor-pointer"
                                    >
                                        <ShieldCheck className="w-4 h-4 shrink-0" />
                                        <span>
                                            {isSubmitting ? "Signing in..." : "Sign in to Legacy AI"}
                                        </span>
                                    </button>
                                </div>
                            </form>
                        </div>
                    </div>
                </div>
            </div>

            <footer className="mt-8 text-center text-xs text-[#475569]">
                Legacy AI Platform | Intelligent COBOL-to-Java Modernization
            </footer>
        </div>
    );
}

export default LoginDashboard;

