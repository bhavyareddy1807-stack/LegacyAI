import React, { useEffect, useState } from "react";
import {
    Mail,
    Lock,
    ShieldCheck,
    ChevronDown,
    AlertCircle,
    Eye,
    EyeOff,
    ArrowLeft,
    ArrowRight,
    Layers,
} from "lucide-react";

const WORKSPACE_ROLES = [
    "Lead Modernization Engineer",
    "Developer",
    "Code Reviewer",
    "QA Engineer",
    "Other",
];

const PREVIEW_SLIDES = [
    {
        title: "Credit Rate Rule",
        cobol: [
            "CALC-RATE.",
            "  IF WS-SCORE >= 750",
            "    MOVE 0.0450 TO RATE",
            "  END-IF.",
        ],
        java: [
            "BigDecimal calcRate(int s) {",
            "  if (s >= 750)",
            '    return rate("0.0450");',
            "}",
        ],
    },
    {
        title: "Surcharge Calculation",
        cobol: [
            "APPLY-SURCHARGE.",
            "  IF WS-AMT > 50000",
            "    MOVE 250.00 TO FEE",
            "  END-IF.",
        ],
        java: [
            "BigDecimal applySurcharge(BigDecimal a) {",
            "  return a.compareTo(LIMIT) > 0",
            "    ? FEE : BigDecimal.ZERO;",
            "}",
        ],
    },
];

export function LoginDashboard({ onLogin, onSuccess, onAuthenticated, onBackToLanding }) {
    const [email, setEmail] = useState("");
    const [password, setPassword] = useState("");
    const [showPassword, setShowPassword] = useState(false);
    const [role, setRole] = useState("Lead Modernization Engineer");
    const [error, setError] = useState("");
    const [isSubmitting, setIsSubmitting] = useState(false);
    const [slideIdx, setSlideIdx] = useState(0);

    useEffect(() => {
        const prefersReduced =
            typeof window !== "undefined" &&
            window.matchMedia &&
            window.matchMedia("(prefers-reduced-motion: reduce)").matches;

        if (prefersReduced) return undefined;

        const timer = setInterval(() => {
            setSlideIdx((prev) => (prev + 1) % PREVIEW_SLIDES.length);
        }, 3600);

        return () => clearInterval(timer);
    }, []);

    const handleSubmit = async (e) => {
        e.preventDefault();
        setError("");

        const trimmedEmail = email.trim();
        if (!trimmedEmail || !/^[^\s@]+@[^\s@]+\.[^\s@]+$/.test(trimmedEmail)) {
            setError("Please enter a valid work email address.");
            return;
        }
        if (!password || password.length < 6) {
            setError("Please enter a valid password (minimum 6 characters).");
            return;
        }

        setIsSubmitting(true);
        try {
            const namePart = trimmedEmail.split("@")[0] || "User";
            const displayName = namePart
                .split(/[._-]+/)
                .filter(Boolean)
                .map((p) => p.charAt(0).toUpperCase() + p.slice(1))
                .join(" ");
            const userSession = {
                name: displayName,
                email: trimmedEmail,
                role,
                jobTitle: role,
                department: "Application Modernization",
                accessLevel: role === "Lead Modernization Engineer" ? "Admin" : "Standard",
                workspace: "Legacy AI Enterprise Workspace",
                notifications: {
                    migrationAlerts: true,
                    equivalenceSummary: true,
                },
                authenticatedAt: new Date().toISOString(),
                memberSince: new Date().toISOString(),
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

    const currentSlide = PREVIEW_SLIDES[slideIdx];

    return (
        <div className="min-h-screen bg-[#F0F6FF] flex flex-col justify-between px-4 py-8 sm:px-6 lg:px-8">
            <div className="max-w-5xl w-full mx-auto mb-4">
                {typeof onBackToLanding === "function" && (
                    <button
                        type="button"
                        onClick={onBackToLanding}
                        className="inline-flex items-center gap-1.5 text-xs font-semibold text-[#2563EB] hover:text-[#1D4ED8] transition-colors"
                    >
                        <ArrowLeft className="w-3.5 h-3.5" />
                        Back to Landing Page
                    </button>
                )}
            </div>

            <div className="flex-1 flex items-center justify-center">
                <div className="w-full max-w-5xl bg-white rounded-2xl shadow-xl shadow-blue-900/10 border border-[#DBEAFE] overflow-hidden grid grid-cols-1 md:grid-cols-12">

                    {/* Left Blue Brand & Code-Preview Panel */}
                    <div className="md:col-span-6 bg-[#0B2545] text-white p-8 sm:p-10 flex flex-col justify-between gap-6">
                        <div className="space-y-4">
                            <div className="flex items-center gap-2.5">
                                <div className="w-9 h-9 rounded-xl bg-[#2563EB] flex items-center justify-center">
                                    <Layers className="w-5 h-5 text-white" />
                                </div>
                                <h1 className="text-2xl font-bold tracking-tight text-white">
                                    Legacy AI
                                </h1>
                            </div>

                            <p className="text-base font-medium text-blue-200">
                                Turning Legacy Complexity into Modern Simplicity.
                            </p>
                            <p className="text-sm leading-relaxed text-slate-300">
                                Transform COBOL applications into modern Java applications while preserving original business logic.
                            </p>
                        </div>

                        {/* COBOL & Java Code-Preview Panels with Animated Conversion Arrow */}
                        <div className="space-y-3">
                            <div className="flex items-center justify-between text-[11px] text-blue-200 font-semibold">
                                <span>{currentSlide.title}</span>
                                <span>COBOL → Java</span>
                            </div>

                            <div className="grid grid-cols-1 sm:grid-cols-11 gap-2 items-center">
                                <div className="sm:col-span-5 rounded-xl border border-slate-700 bg-[#09234A] p-3 font-mono text-[10px] leading-5 text-slate-200">
                                    {currentSlide.cobol.map((line, i) => (
                                        <div key={i} className="truncate">{line}</div>
                                    ))}
                                </div>

                                <div className="sm:col-span-1 flex justify-center py-1">
                                    <div className="w-7 h-7 rounded-full bg-[#2563EB] text-white flex items-center justify-center motion-safe:animate-pulse">
                                        <ArrowRight className="w-3.5 h-3.5" />
                                    </div>
                                </div>

                                <div className="sm:col-span-5 rounded-xl border border-blue-500/40 bg-[#09234A] p-3 font-mono text-[10px] leading-5 text-blue-100">
                                    {currentSlide.java.map((line, i) => (
                                        <div key={i} className="truncate">{line}</div>
                                    ))}
                                </div>
                            </div>

                            {/* Carousel Indicators */}
                            <div className="flex items-center justify-center gap-1.5 pt-1">
                                {PREVIEW_SLIDES.map((slide, idx) => (
                                    <button
                                        key={slide.title}
                                        type="button"
                                        aria-label={`Preview ${slide.title}`}
                                        onClick={() => setSlideIdx(idx)}
                                        className={`h-1.5 rounded-full transition-all duration-200 ${
                                            idx === slideIdx ? "w-5 bg-[#2563EB]" : "w-1.5 bg-slate-600"
                                        }`}
                                    />
                                ))}
                            </div>
                        </div>
                    </div>

                    {/* Right White Login Panel */}
                    <div className="md:col-span-6 bg-white p-8 sm:p-10 flex flex-col justify-center">
                        <div className="max-w-md w-full mx-auto">
                            <h2 className="text-2xl font-bold text-[#0F172A]">
                                Welcome Back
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

                            <form onSubmit={handleSubmit} className="mt-7 space-y-5" noValidate>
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
                                            type={showPassword ? "text" : "password"}
                                            required
                                            value={password}
                                            onChange={(e) => setPassword(e.target.value)}
                                            placeholder="Enter your password"
                                            className="w-full pl-10 pr-10 py-2.5 text-sm text-[#0F172A] bg-white border border-[#DBEAFE] rounded-xl focus:outline-none focus:ring-2 focus:ring-[#2563EB]/25 focus:border-[#2563EB] transition"
                                        />
                                        <button
                                            type="button"
                                            onClick={() => setShowPassword((prev) => !prev)}
                                            aria-label={showPassword ? "Hide password" : "Show password"}
                                            className="absolute right-3 top-1/2 -translate-y-1/2 text-[#475569] hover:text-[#0F172A]"
                                        >
                                            {showPassword ? <EyeOff className="w-4 h-4" /> : <Eye className="w-4 h-4" />}
                                        </button>
                                    </div>
                                </div>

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

                                <div className="pt-1">
                                    <button
                                        type="submit"
                                        disabled={isSubmitting}
                                        className="w-full inline-flex items-center justify-center gap-2 bg-[#2563EB] hover:bg-[#1D4ED8] disabled:opacity-60 text-white text-sm font-semibold py-3 px-4 rounded-xl shadow-sm transition-all duration-200 cursor-pointer"
                                    >
                                        <ShieldCheck className="w-4 h-4 shrink-0" />
                                        <span>
                                            {isSubmitting ? "Signing in..." : "Sign In to Legacy AI"}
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

