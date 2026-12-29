import { useCallback, useEffect, useState } from "react";
import { HugeiconsIcon } from "@hugeicons/react";
import { Delete02Icon, File02Icon } from "@hugeicons/core-free-icons";
import { Button } from "@/components/ui/button";
import { Field, Select } from "@/components/ui/field";
import { Notice, Panel, Working } from "@/components/ui/panel";
import { api, EFFORT, getJSON, type CheckReport, type Settings } from "@/lib/api";
import { useApp } from "@/lib/app";

export function SettingsView() {
  const { settings, refreshSettings, toast, fail } = useApp();
  const [checking, setChecking] = useState(false);
  const [report, setReport] = useState<CheckReport | null>(null);
  const [error, setError] = useState("");
  const [templates, setTemplates] = useState<{ name: string }[]>([]);

  const loadTemplates = useCallback(async () => setTemplates(await getJSON<{ name: string }[]>("/api/templates")), []);
  useEffect(() => {
    refreshSettings().catch(fail);
    loadTemplates().catch(fail);
  }, [refreshSettings, loadTemplates, fail]);

  async function check() {
    setChecking(true);
    setError("");
    setReport(null);
    try {
      const result = await getJSON<{ report: CheckReport }>("/api/check", { method: "POST" });
      setReport(result.report);
      await refreshSettings();
    } catch (problem) {
      setError(problem instanceof Error ? problem.message : String(problem));
    }
    setChecking(false);
  }

  async function save(patch: Partial<Pick<Settings, "model" | "effort">>) {
    try {
      await getJSON("/api/settings", { method: "PUT", json: patch });
      await refreshSettings();
      toast("저장했습니다.");
    } catch (problem) {
      fail(problem);
    }
  }

  async function removeTemplate(name: string) {
    if (!window.confirm(`"${name}" 양식을 보관함에서 지울까요? 이미 만든 기록에는 영향이 없습니다.`)) return;
    try {
      await api(`/api/templates/${encodeURIComponent(name)}`, { method: "DELETE" });
      await loadTemplates();
    } catch (problem) {
      fail(problem);
    }
  }

  if (!settings) return <Working>설정을 불러오고 있습니다.</Working>;
  const models = settings.models.length ? settings.models : [settings.model];

  return (
    <div className="thin-scroll h-full overflow-y-auto pr-1">
      <div className="grid gap-3 pb-8 lg:grid-cols-2">
        <Panel title="Timely 연결" bodyClassName="flex flex-col gap-3" className="lg:col-span-2">
          <p className="text-sm">
            {settings.has_key
              ? `연동 키가 들어 있습니다(${settings.key_hint}).`
              : "연동 키가 없습니다. 아래 파일을 메모장으로 열어 TIMELY_API_KEY= 뒤에 키를 붙여 넣고 저장해 주세요."}
          </p>
          <code className="rounded-md bg-muted px-2 py-1 text-xs break-all text-muted-foreground">{settings.env_path}</code>
          <div className="flex flex-wrap items-center gap-3">
            <Button onClick={check} disabled={!settings.has_key || checking}>
              연결 확인
            </Button>
            <span className="text-xs text-muted-foreground">모델 목록을 받고 아주 짧은 호출을 두 번 보냅니다.</span>
          </div>
          {checking && <Working>확인하고 있습니다.</Working>}
          {error && <Notice>{error}</Notice>}
          {report && (
            <dl className="grid grid-cols-[10rem_1fr] gap-x-3 gap-y-1.5 text-sm">
              <dt className="text-muted-foreground">결과</dt>
              <dd>연결됐습니다. 시험 호출에 "{report.reply}"라고 답했습니다.</dd>
              <dt className="text-muted-foreground">사용할 모델</dt>
              <dd>
                {report.model}
                {report.model_changed && ` (${report.wanted_model}은 목록에 없어 바꿨습니다)`}
              </dd>
              <dt className="text-muted-foreground">쓸 수 있는 모델</dt>
              <dd className="break-words">{report.models.join(", ") || "목록을 받지 못했습니다"}</dd>
              <dt className="text-muted-foreground">정리 깊이 지정</dt>
              <dd>{report.caps.effort ? "됩니다" : "안 됩니다. 기본 깊이로 정리합니다."}</dd>
              <dt className="text-muted-foreground">정해진 틀로 답 받기</dt>
              <dd>{report.caps.format ? "됩니다" : "안 됩니다. 글로 지시해서 받습니다."}</dd>
            </dl>
          )}
        </Panel>

        <Panel title="모델과 정리 깊이" bodyClassName="flex flex-col gap-4">
          <Field
            label="모델"
            hint={
              settings.models.length
                ? "연결 확인에서 받은, 이 계정으로 쓸 수 있는 모델입니다."
                : "연결 확인을 하면 쓸 수 있는 모델 목록이 채워집니다."
            }
          >
            <Select value={settings.model} onChange={(event) => save({ model: event.target.value })}>
              {models.map((model) => (
                <option key={model}>{model}</option>
              ))}
            </Select>
          </Field>
          <Field label="정리 깊이" hint="깊을수록 더 꼼꼼히 읽지만 시간과 토큰이 더 듭니다.">
            <Select value={settings.effort} onChange={(event) => save({ effort: event.target.value })}>
              {settings.efforts.map((effort) => (
                <option key={effort} value={effort}>
                  {EFFORT[effort] ?? effort}
                </option>
              ))}
            </Select>
          </Field>
        </Panel>

        <Panel title="양식 보관함" bodyClassName="p-1">
          {templates.length ? (
            <ul className="flex flex-col gap-0.5">
              {templates.map((template) => (
                <li key={template.name} className="flex items-center gap-2.5 rounded-lg p-2 hover:bg-muted/40">
                  <div className="flex h-7 w-7 shrink-0 items-center justify-center rounded-md border border-border/60 bg-muted/50 text-muted-foreground">
                    <HugeiconsIcon icon={File02Icon} size={13} />
                  </div>
                  <span className="min-w-0 flex-1 truncate text-sm">{template.name}</span>
                  <button
                    type="button"
                    aria-label={`${template.name} 지우기`}
                    onClick={() => removeTemplate(template.name)}
                    className="rounded-md p-1.5 text-muted-foreground transition-colors hover:bg-destructive/10 hover:text-destructive"
                  >
                    <HugeiconsIcon icon={Delete02Icon} size={14} />
                  </button>
                </li>
              ))}
            </ul>
          ) : (
            <p className="p-2 text-xs text-muted-foreground">
              올린 양식이 없습니다. 양식은 기록 화면의 "양식 파일 완성"에서 올립니다.
            </p>
          )}
        </Panel>
      </div>
    </div>
  );
}
