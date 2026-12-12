import React from 'react';
import {
  Layers,
  ArrowRight,
  Code2,
  ShieldCheck,
  GitBranch,
  Activity,
  Mail,
} from 'lucide-react';
import { Button } from '../ui/Button';

const FEATURES = [
  {
    icon: Code2,
    title: 'AST & Business Rule Extraction',
    description:
      'Parses legacy COBOL paragraphs, copybooks, and packed-decimal fields into traceable business rules.',
  },
  {
    icon: GitBranch,
    title: 'Clean Java Synthesis',
    description:
      'Generates readable, strongly typed Java classes preserving BigDecimal precision and original control flow.',
  },
  {
    icon: ShieldCheck,
    title: 'Migration-Aware Code Review',
    description:
      'Flags rounding edge cases, unsupported constructs, and semantic parity risks with suggested fixes.',
  },
  {
    icon: Activity,
    title: 'Behavioural Equivalence Testing',
    description:
      'Executes original COBOL and modernized Java side-by-side with identical inputs to verify output parity.',
  },
];

export function LandingPage({ onNavigateLogin = () => {} }) {
  const scrollToSection = (id) => {
    if (id === 'top') {
      window.scrollTo({ top: 0, behavior: 'smooth' });
      return;
    }
    const el = document.getElementById(id);
    if (el?.scrollIntoView) {
      el.scrollIntoView({ behavior: 'smooth', block: 'start' });
    }
  };

  return (
    <div className="min-h-screen bg-[#F0F6FF] text-[#0F172A] flex flex-col overflow-x-hidden">
      {/* Sticky Header Navigation */}
      <header className="sticky top-0 z-30 bg-white/90 backdrop-blur-md border-b border-[#DBEAFE]">
        <div className="max-w-7xl mx-auto px-4 sm:px-6 lg:px-8 h-16 flex items-center justify-between gap-4">
          <button
            type="button"
            onClick={() => scrollToSection('top')}
            className="flex items-center gap-2.5 text-left"
          >
            <div className="w-9 h-9 rounded-xl bg-[#0B2545] text-white flex items-center justify-center shadow-sm">
              <Layers className="w-5 h-5 text-[#93C5FD]" />
            </div>
            <span className="text-lg font-bold tracking-tight text-[#0F172A]">
              Legacy AI
            </span>
          </button>

          <nav
            aria-label="Landing Navigation"
            className="hidden md:flex items-center gap-7 text-sm font-medium text-[#475569]"
          >
            <button
              type="button"
              onClick={() => scrollToSection('top')}
              className="hover:text-[#2563EB] transition-colors"
            >
              Home
            </button>
            <button
              type="button"
              onClick={() => scrollToSection('features')}
              className="hover:text-[#2563EB] transition-colors"
            >
              Features
            </button>
            <button
              type="button"
              onClick={() => scrollToSection('about')}
              className="hover:text-[#2563EB] transition-colors"
            >
              About
            </button>
            <button
              type="button"
              onClick={() => scrollToSection('contact')}
              className="hover:text-[#2563EB] transition-colors"
            >
              Contact
            </button>
          </nav>

          <div className="flex items-center gap-2.5">
            <button
              type="button"
              onClick={onNavigateLogin}
              className="px-3.5 py-2 rounded-lg text-sm font-semibold text-[#0F172A] hover:bg-[#EAF3FF] transition-colors"
            >
              Login
            </button>
            <Button type="button" variant="primary" onClick={onNavigateLogin}>
              Get Started
            </Button>
          </div>
        </div>
      </header>

      {/* Main Two-Column Hero Section */}
      <main className="flex-1">
        <section className="relative max-w-7xl mx-auto px-4 sm:px-6 lg:px-8 pt-14 pb-20 lg:pt-20 lg:pb-24">
          {/* Subtle Background Blue Waves */}
          <div aria-hidden="true" className="pointer-events-none absolute inset-x-0 bottom-0 overflow-hidden opacity-45">
            <svg
              viewBox="0 0 1440 160"
              className="w-full h-32 text-[#DBEAFE] animate-wave-float"
              preserveAspectRatio="none"
            >
              <path
                fill="currentColor"
                d="M0,96L60,85.3C120,75,240,53,360,58.7C480,64,600,96,720,106.7C840,117,960,107,1080,90.7C1200,75,1320,53,1380,42.7L1440,32L1440,160L0,160Z"
              />
            </svg>
          </div>

          <div className="relative z-10 grid grid-cols-1 lg:grid-cols-12 gap-10 items-center">
            {/* Left Column */}
            <div className="lg:col-span-6 space-y-6 animate-fade-in-up">
              <p className="text-sm font-semibold tracking-wide text-[#2563EB]">
                Turning Legacy Complexity into Modern Simplicity.
              </p>

              <h1 className="text-4xl sm:text-5xl font-extrabold tracking-tight text-[#0F172A] leading-[1.14]">
                Modernise Legacy Systems. Preserve{' '}
                <span className="text-[#2563EB]">What Matters.</span>
              </h1>

              <p className="text-base sm:text-lg text-[#475569] leading-relaxed max-w-xl">
                Transform legacy COBOL applications into modern Java applications while preserving original business logic, functionality and execution behaviour.
              </p>

              <div className="flex flex-wrap items-center gap-3.5 pt-2">
                <Button
                  type="button"
                  variant="primary"
                  onClick={onNavigateLogin}
                  className="px-6 py-3 text-sm rounded-xl"
                >
                  <span>Get Started</span>
                  <ArrowRight className="w-4 h-4" />
                </Button>
                <Button
                  type="button"
                  variant="secondary"
                  onClick={() => scrollToSection('features')}
                  className="px-6 py-3 text-sm rounded-xl"
                >
                  Explore Features
                </Button>
              </div>
            </div>

            {/* Right Column: Live Modernization Preview Card */}
            <div className="lg:col-span-6 animate-fade-in-up-delayed">
              <div className="rounded-2xl border border-[#DBEAFE] bg-white shadow-xl shadow-blue-900/10 overflow-hidden">
                <div className="flex items-center justify-between border-b border-[#DBEAFE] bg-[#EAF3FF] px-5 py-3">
                  <span className="text-xs font-bold text-[#0F172A]">
                    Live Modernization Preview
                  </span>
                  <span className="rounded-full bg-[#2563EB] px-2.5 py-0.5 text-[11px] font-semibold text-white">
                    COBOL → Java
                  </span>
                </div>

                <div className="p-5 grid grid-cols-1 sm:grid-cols-11 gap-3 items-center">
                  {/* Dark COBOL Panel */}
                  <div className="sm:col-span-5 rounded-xl bg-[#0B2545] text-slate-100 p-4 font-mono text-[11px] leading-5 border border-slate-700/60">
                    <div className="text-[10px] font-sans font-semibold uppercase tracking-wider text-blue-300 mb-2">
                      Original COBOL
                    </div>
                    <div className="text-slate-300">CALC-RATE.</div>
                    <div className="text-blue-200">{'  IF WS-SCORE >= 750'}</div>
                    <div className="text-slate-200">{'    MOVE 0.0450 TO RATE'}</div>
                    <div className="text-slate-300">{'  ELSE'}</div>
                    <div className="text-slate-200">{'    MOVE 0.0600 TO RATE'}</div>
                    <div className="text-slate-300">{'  END-IF.'}</div>
                  </div>

                  {/* Animated Conversion Arrow */}
                  <div className="sm:col-span-1 flex sm:flex-col items-center justify-center gap-1 py-1">
                    <div className="w-8 h-8 rounded-full bg-[#EAF3FF] border border-[#DBEAFE] text-[#2563EB] flex items-center justify-center shadow-sm motion-safe:animate-pulse">
                      <ArrowRight className="w-4 h-4" />
                    </div>
                  </div>

                  {/* Dark Java Panel */}
                  <div className="sm:col-span-5 rounded-xl bg-[#0B2545] text-slate-100 p-4 font-mono text-[11px] leading-5 border border-slate-700/60">
                    <div className="text-[10px] font-sans font-semibold uppercase tracking-wider text-emerald-300 mb-2">
                      Generated Java
                    </div>
                    <div className="text-blue-200">BigDecimal calcRate(int s) {'{'}</div>
                    <div className="text-slate-200">{'  if (s >= 750)'}</div>
                    <div className="text-emerald-300">{'    return rate("0.0450");'}</div>
                    <div className="text-slate-200">{'  return rate("0.0600");'}</div>
                    <div className="text-blue-200">{'}'}</div>
                  </div>
                </div>
              </div>
            </div>
          </div>
        </section>

        {/* Features Section */}
        <section id="features" className="bg-white border-y border-[#DBEAFE] py-16">
          <div className="max-w-7xl mx-auto px-4 sm:px-6 lg:px-8">
            <div className="max-w-2xl mb-10">
              <h2 className="text-2xl font-bold text-[#0F172A]">
                Enterprise Modernization Capabilities
              </h2>
              <p className="mt-2 text-sm text-[#475569]">
                Structured COBOL analysis, Java synthesis, and equivalence verification designed for mission-critical workloads.
              </p>
            </div>

            <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-6">
              {FEATURES.map(({ icon: Icon, title, description }) => (
                <div
                  key={title}
                  className="rounded-xl border border-[#DBEAFE] bg-[#F0F6FF]/50 hover:bg-[#EAF3FF]/70 hover:border-[#2563EB]/40 p-5 space-y-3 transition-all duration-200"
                >
                  <div className="w-10 h-10 rounded-lg bg-blue-100 text-[#2563EB] flex items-center justify-center">
                    <Icon className="w-5 h-5" />
                  </div>
                  <h3 className="text-sm font-bold text-[#0F172A]">{title}</h3>
                  <p className="text-xs text-[#475569] leading-relaxed">{description}</p>
                </div>
              ))}
            </div>
          </div>
        </section>

        {/* About & Contact Sections */}
        <section
          id="about"
          className="max-w-7xl mx-auto px-4 sm:px-6 lg:px-8 py-16 grid grid-cols-1 md:grid-cols-2 gap-8"
        >
          <div className="rounded-2xl border border-[#DBEAFE] bg-white p-6 space-y-2.5 shadow-sm">
            <h2 className="text-lg font-bold text-[#0F172A]">About Legacy AI</h2>
            <p className="text-sm text-[#475569] leading-relaxed">
              Legacy AI combines COBOL AST parsing, structured business-rule extraction, Java code generation, static code review, and differential equivalence testing so engineering teams can evaluate every conversion transparently.
            </p>
          </div>

          <div
            id="contact"
            className="rounded-2xl border border-[#DBEAFE] bg-white p-6 space-y-2.5 shadow-sm"
          >
            <h2 className="text-lg font-bold text-[#0F172A]">Contact</h2>
            <p className="text-sm text-[#475569] leading-relaxed">
              Ready to evaluate Legacy AI on your COBOL repositories? Sign in to the workspace or reach our modernization engineering team.
            </p>
            <div className="pt-1 flex items-center gap-2 text-xs font-semibold text-[#2563EB]">
              <Mail className="w-4 h-4" />
              <span>engineering@legacyai.dev</span>
            </div>
          </div>
        </section>
      </main>

      <footer className="border-t border-[#DBEAFE] bg-white py-5 text-center text-xs text-[#475569]">
        Legacy AI Platform | Turning Legacy Complexity into Modern Simplicity.
      </footer>
    </div>
  );
}

export default LandingPage;
