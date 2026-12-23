"use client";

import Image from "next/image";
import ToolTip from '@/components/ToolTip';
import { Button } from '@/components/ui/button';
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from '@/components/ui/select';
import { Switch } from '@/components/ui/switch';
import { Textarea } from '@/components/ui/textarea';
import { Dialog, DialogClose, DialogContent, DialogDescription, DialogTitle, DialogTrigger } from '@/components/ui/dialog';
import { Pencil, SlidersHorizontal, X } from 'lucide-react';
import React, { useRef, useState } from 'react';
import { useTranslations } from 'next-intl';
import { useDispatch } from 'react-redux';
import { PresentationConfig, ToneType, VerbosityType } from '../type';
import { cn } from '@/lib/utils';
import { getApiUrl } from '@/utils/api';
import { setLLMConfig } from '@/store/slices/userConfig';
import type { LLMConfig } from '@/types/llm_config';

interface ConfigurationSelectsProps {
    config: PresentationConfig;
    onConfigChange: (key: keyof PresentationConfig, value: any) => void;
    compact?: boolean;
}

type ModelOption = {
    group_id: string;
    group_name: string;
    rate_multiplier?: number;
    image_price_1k?: number;
    id: string;
    name: string;
};

type ModelSettings = {
    text_group_id: string;
    text_model: string;
    image_group_id: string;
    image_model: string;
};

const modelValue = (groupId: string, model: string) => `${groupId}|${model}`;

const toggleClassName =
    'h-[22px] w-[36px] border-0 bg-[#D8D8DD] data-[state=checked]:bg-[#7A5AF8] ';

const toneLabelKeys: Record<string, string> = {
    [ToneType.Default]: 'default',
    [ToneType.Casual]: 'casual',
    [ToneType.Professional]: 'professional',
    [ToneType.Funny]: 'funny',
    [ToneType.Educational]: 'educational',
    [ToneType.Sales_Pitch]: 'salesPitch',
};

const verbosityLabelKeys: Record<string, string> = {
    [VerbosityType.Concise]: 'concise',
    [VerbosityType.Standard]: 'standard',
    [VerbosityType.Text_Heavy]: 'textHeavy',
};

const AdvanceSettings = ({
    config,
    onConfigChange,
    compact = false,
}: ConfigurationSelectsProps) => {
    const t = useTranslations('upload.advanced');
    const [openAdvanced, setOpenAdvanced] = useState(false);
    const [openSelect, setOpenSelect] = useState<'tone' | 'verbosity' | 'textModel' | 'imageModel' | null>(null);
    const [models, setModels] = useState<ModelOption[]>([]);
    const [modelSettings, setModelSettings] = useState<ModelSettings | null>(null);
    const [modelError, setModelError] = useState('');
    const [savingModels, setSavingModels] = useState(false);
    const dispatch = useDispatch();
    const instructionsRef = useRef<HTMLTextAreaElement>(null);

    const [advancedDraft, setAdvancedDraft] = useState({
        tone: config.tone,
        verbosity: config.verbosity,
        instructions: config.instructions,
        includeTableOfContents: config.includeTableOfContents,
        includeTitleSlide: config.includeTitleSlide,
    });

    const syncDraftFromConfig = () => {
        setAdvancedDraft({
            tone: config.tone,
            verbosity: config.verbosity,
            instructions: config.instructions,
            includeTableOfContents: config.includeTableOfContents,
            includeTitleSlide: config.includeTitleSlide,
        });
    };

    const handleOpenAdvanced = () => {
        syncDraftFromConfig();
        setOpenSelect(null);
        setOpenAdvanced(true);
        setModelError('');
        void fetch(getApiUrl('/api/v1/auth/sub2api/models'), { credentials: 'include', cache: 'no-store' })
            .then(async (response) => {
                if (!response.ok) throw new Error('model catalog unavailable');
                const data = await response.json();
                const preferences = data.preferences as Partial<ModelSettings> | undefined;
                setModels(Array.isArray(data.models) ? data.models : []);
                setModelSettings(preferences ? {
                    text_group_id: preferences.text_group_id || '',
                    text_model: preferences.text_model || '',
                    image_group_id: preferences.image_group_id || '',
                    image_model: preferences.image_model || '',
                } : null);
            })
            .catch(() => setModelError(t('modelsUnavailable')));
    };

    const handleSaveAdvanced = async () => {
        setSavingModels(true);
        onConfigChange('tone', advancedDraft.tone);
        onConfigChange('verbosity', advancedDraft.verbosity);
        onConfigChange('instructions', advancedDraft.instructions);
        onConfigChange('includeTableOfContents', advancedDraft.includeTableOfContents);
        onConfigChange('includeTitleSlide', advancedDraft.includeTitleSlide);
        if (modelSettings) {
            try {
                const imageModels = models.filter((model) => /^gpt-image-/i.test(model.id));
                const response = await fetch(getApiUrl('/api/v1/auth/sub2api/models'), {
                    method: 'PUT',
                    credentials: 'include',
                    headers: { 'Content-Type': 'application/json' },
                    body: JSON.stringify(imageModels.length ? modelSettings : {
                        text_group_id: modelSettings.text_group_id,
                        text_model: modelSettings.text_model,
                    }),
                });
                if (!response.ok) throw new Error('save failed');
                const runtimeResponse = await fetch(getApiUrl('/api/v1/auth/sub2api/runtime'), { credentials: 'include', cache: 'no-store' });
                if (runtimeResponse.ok) {
                    const runtime = await runtimeResponse.json();
                    dispatch(setLLMConfig((runtime.config || runtime) as LLMConfig));
                }
                setModelError('');
            } catch {
                setModelError(t('modelsSaveFailed'));
                setSavingModels(false);
                return;
            }
        }
        setSavingModels(false);
        setOpenSelect(null);
        setOpenAdvanced(false);
    };

    const textModels = models.filter((model) => /^(gpt-[456]|o[134]|deepseek[-.]|grok[-.]|qwen[-.]|kimi[-.]|glm[-.]|doubao[-.]|gemini[-.])/i.test(model.id) && !/image|vision|nano-banana|audio|video|whisper|rerank|moderation|tts|sora/i.test(model.id));
    const imageModels = models.filter((model) => /^gpt-image-/i.test(model.id));

    return (
        <Dialog open={openAdvanced} onOpenChange={(open) => {
            setOpenAdvanced(open);
            if (!open) setOpenSelect(null);
        }}>
            <div className={cn(!compact && "ms-auto")}>
                <ToolTip content={t('title')}>
                    <DialogTrigger asChild>
                        <button
                            aria-label={t('title')}
                            title={t('title')}
                            type="button"
                            onClick={handleOpenAdvanced}
                            className={cn(
                                "flex items-center justify-center rounded-full border bg-white text-[#1C1C27] transition hover:bg-[#F7F7FA] focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-[#5141E5]/25",
                                compact
                                    ? "h-[34px] w-[42px] border-[#EDEEEF] shadow-none"
                                    : "h-10 w-10 border-[#E4E5E8] shadow-sm min-[1800px]:h-11 min-[1800px]:w-11 min-[2200px]:h-12 min-[2200px]:w-12"
                            )}
                            data-testid="advanced-settings-button"
                        >
                            {compact ? <Image src="/generate/settings.svg" alt="" width={14} height={14} /> : <SlidersHorizontal aria-hidden="true" className="h-4 w-4" />}
                        </button>
                    </DialogTrigger>
                </ToolTip>
            </div>

            <DialogContent
                hideDefaultClose
                overlayClassName="z-[70] bg-black/35 backdrop-blur-none"
                className="z-[71] mt-[54px] block w-[calc(100vw-2rem)] max-w-[640px] overflow-visible border-0 bg-transparent p-0 shadow-none min-[1800px]:max-w-[720px] min-[2200px]:max-w-[800px]"
                onOpenAutoFocus={(event) => {
                    event.preventDefault();
                    instructionsRef.current?.focus({ preventScroll: true });
                }}
                onEscapeKeyDown={(event) => {
                    if (openSelect !== null) {
                        event.preventDefault();
                        setOpenSelect(null);
                    }
                }}
            >
                <DialogClose
                    type="button"
                    aria-label={t('closeAdvanced')}
                    className="absolute -top-[62px] end-2 flex h-[50px] w-[50px] items-center justify-center rounded-full border border-[#E7E7EC] bg-white text-[#2C2B35] shadow-sm transition hover:bg-[#F8F8FB] min-[1800px]:h-[56px] min-[1800px]:w-[56px]"
                >
                    <X className="h-3.5 w-3.5 min-[1800px]:h-4 min-[1800px]:w-4" />
                </DialogClose>

                <div className="overflow-hidden rounded-[24px] border border-[#E7E9F2] bg-[#F3F3F6] shadow-[0_24px_80px_rgba(15,23,42,0.20)]">
                    <div className="flex items-start justify-between gap-4 bg-[#F8F8FA] px-6 py-[22px] min-[1800px]:px-8 min-[1800px]:py-7">
                        <div>
                            <DialogTitle className="font-syne text-lg font-semibold leading-none tracking-normal text-[#191919] min-[1800px]:text-xl min-[2200px]:text-2xl">
                                {t('title')}
                            </DialogTitle>
                            <DialogDescription className="mt-1 text-sm text-[#808080] min-[1800px]:text-base">{t('description')}</DialogDescription>
                        </div>

                        <Button
                            type="button"
                            onClick={handleSaveAdvanced}
                            disabled={savingModels}
                            style={{
                                background:
                                    'linear-gradient(270deg, #D5CAFC 2.4%, #E3D2EB 27.88%, #F4DCD3 69.23%, #FDE4C2 100%)',
                            }}
                            className="rounded-full px-[28px] py-[10px] font-syne text-xs font-semibold text-[#1E1D2B] shadow-none hover:opacity-95 min-[1800px]:px-8 min-[1800px]:py-3 min-[1800px]:text-sm"
                        >
                            {savingModels ? t('saving') : t('save')}
                        </Button>
                    </div>

                    <div className="bg-[#ECE8F6] px-6 py-5 min-[1800px]:px-8 min-[1800px]:py-6">
                        <div className="flex items-start gap-2">
                            <Pencil className="mt-[3px] h-3.5 w-3.5 text-[#1C1B24] min-[1800px]:h-4 min-[1800px]:w-4" />
                            <div className="w-full">
                                <label
                                    htmlFor="advanced-instructions"
                                    className="block font-syne text-sm font-semibold leading-none text-[#1F1D2A] min-[1800px]:text-base"
                                >
                                    {t('writeInstructions')}
                                </label>
                                <Textarea
                                    id="advanced-instructions"
                                    ref={instructionsRef}
                                    value={advancedDraft.instructions}
                                    rows={2}
                                    onChange={(event) =>
                                        setAdvancedDraft((prev) => ({ ...prev, instructions: event.target.value }))
                                    }
                                    placeholder={t('instructionsPlaceholder')}
                                    className="mt-1 min-h-[64px] resize-none border-0 bg-transparent p-0 text-sm leading-[1.3] text-[#242430] shadow-none placeholder:text-[#7C7B87] focus-visible:ring-0 focus-visible:ring-offset-0 min-[1800px]:min-h-[80px] min-[1800px]:text-base"
                                />
                            </div>
                        </div>
                    </div>

                    <div className="space-y-4 px-6 pb-5 pt-3.5 min-[1800px]:space-y-5 min-[1800px]:px-8 min-[1800px]:pb-7 min-[1800px]:pt-5">
                        {modelSettings && (
                            <div className="rounded-2xl border border-[#E1DDF8] bg-[#F8F6FF] p-4">
                                <div className="mb-3">
                                    <p className="font-syne text-sm font-semibold text-[#1F1D2A] min-[1800px]:text-base">{t('modelsTitle')}</p>
                                    <p className="mt-1 text-xs text-[#747182]">{t('modelsDescription')}</p>
                                </div>
                                <div className="grid gap-3">
                                    <Select
                                        open={openSelect === 'textModel'}
                                        onOpenChange={(open) => setOpenSelect(open ? 'textModel' : null)}
                                        value={modelValue(modelSettings.text_group_id, modelSettings.text_model)}
                                        onValueChange={(value) => {
                                            const [text_group_id, text_model] = value.split('|');
                                            setModelSettings({ ...modelSettings, text_group_id, text_model });
                                        }}
                                    >
                                        <SelectTrigger className="h-auto min-h-10 rounded-xl border-[#DBDBE1] bg-white px-3 py-2 text-left text-sm text-[#2C2B37] shadow-none focus:ring-0">
                                            <SelectValue placeholder={t('textModel')} />
                                        </SelectTrigger>
                                        <SelectContent className="z-[120] font-syne">
                                            {textModels.map((model) => (
                                                <SelectItem key={modelValue(model.group_id, model.id)} value={modelValue(model.group_id, model.id)} className="text-sm">
                                                    {model.name} · {model.group_name}{model.rate_multiplier != null ? ` · ${model.rate_multiplier}×` : ''}
                                                </SelectItem>
                                            ))}
                                        </SelectContent>
                                    </Select>
                                    <Select
                                        open={openSelect === 'imageModel'}
                                        onOpenChange={(open) => setOpenSelect(open ? 'imageModel' : null)}
                                        value={modelValue(modelSettings.image_group_id, modelSettings.image_model)}
                                        onValueChange={(value) => {
                                            const [image_group_id, image_model] = value.split('|');
                                            setModelSettings({ ...modelSettings, image_group_id, image_model });
                                        }}
                                    >
                                        <SelectTrigger className="h-auto min-h-10 rounded-xl border-[#DBDBE1] bg-white px-3 py-2 text-left text-sm text-[#2C2B37] shadow-none focus:ring-0">
                                            <SelectValue placeholder={t('imageModel')} />
                                        </SelectTrigger>
                                        <SelectContent className="z-[120] font-syne">
                                            {imageModels.map((model) => (
                                                <SelectItem key={modelValue(model.group_id, model.id)} value={modelValue(model.group_id, model.id)} className="text-sm">
                                                    {model.name} · {model.group_name}{model.image_price_1k != null ? ` · $${model.image_price_1k}/1K` : ''}
                                                </SelectItem>
                                            ))}
                                        </SelectContent>
                                    </Select>
                                </div>
                            </div>
                        )}
                        {modelError && <p className="text-xs text-red-600">{modelError}</p>}
                        <div className="flex items-center justify-between gap-3">
                            <label className="font-syne text-sm font-semibold leading-none text-[#1F1D2A] min-[1800px]:text-base">{t('tone')}</label>
                            <Select
                                open={openSelect === 'tone'}
                                onOpenChange={(open) => setOpenSelect(open ? 'tone' : null)}
                                value={advancedDraft.tone}
                                onValueChange={(value) =>
                                    setAdvancedDraft((prev) => ({ ...prev, tone: value as ToneType }))
                                }

                            >
                                <SelectTrigger className="w-[120px] rounded-xl border-[#DBDBE1] bg-white p-2.5 font-syne text-sm font-medium capitalize text-[#2C2B37] shadow-none focus:ring-0 focus-visible:ring-0 min-[1800px]:w-[140px] min-[1800px]:text-base">
                                    <SelectValue placeholder={t('selectTone')} />
                                </SelectTrigger>
                                <SelectContent className="z-[120] font-syne">
                                    {Object.values(ToneType).map((tone) => (
                                        <SelectItem key={tone} value={tone} className="text-sm font-medium capitalize min-[1800px]:text-base">
                                            {t(`toneOptions.${toneLabelKeys[tone] ?? "default"}`)}
                                        </SelectItem>
                                    ))}
                                </SelectContent>
                            </Select>
                        </div>

                        <div className="flex items-center justify-between gap-3">
                            <label className="font-syne text-sm font-semibold leading-none text-[#1F1D2A] min-[1800px]:text-base">{t('verbosity')}</label>
                            <Select
                                open={openSelect === 'verbosity'}
                                onOpenChange={(open) => setOpenSelect(open ? 'verbosity' : null)}
                                value={advancedDraft.verbosity}
                                onValueChange={(value) =>
                                    setAdvancedDraft((prev) => ({ ...prev, verbosity: value as VerbosityType }))
                                }
                            >
                                <SelectTrigger className="w-[120px] rounded-xl border-[#DBDBE1] bg-white p-2.5 font-syne text-sm font-medium capitalize text-[#2C2B37] shadow-none focus:ring-0 focus-visible:ring-0 min-[1800px]:w-[140px] min-[1800px]:text-base">
                                    <SelectValue placeholder={t('selectVerbosity')} />
                                </SelectTrigger>
                                <SelectContent className="z-[120] font-syne">
                                    {Object.values(VerbosityType).map((verbosity) => (
                                        <SelectItem key={verbosity} value={verbosity} className="text-sm font-medium capitalize min-[1800px]:text-base">
                                            {t(`verbosityOptions.${verbosityLabelKeys[verbosity] ?? "standard"}`)}
                                        </SelectItem>
                                    ))}
                                </SelectContent>
                            </Select>
                        </div>

                        <div className="flex items-center justify-between gap-3">
                            <label className="font-syne text-sm font-semibold leading-none text-[#1F1D2A] min-[1800px]:text-base">
                                {t('includeToc')}
                            </label>
                            <Switch
                                checked={advancedDraft.includeTableOfContents}
                                onCheckedChange={(checked) =>
                                    setAdvancedDraft((prev) => ({ ...prev, includeTableOfContents: checked }))
                                }
                                className={toggleClassName}
                            />
                        </div>

                        <div className="flex items-center justify-between gap-3">
                            <label className="font-syne text-sm font-semibold leading-none text-[#1F1D2A] min-[1800px]:text-base">{t('titleSlide')}</label>
                            <Switch
                                checked={advancedDraft.includeTitleSlide}
                                onCheckedChange={(checked) =>
                                    setAdvancedDraft((prev) => ({ ...prev, includeTitleSlide: checked }))
                                }
                                className={toggleClassName}
                            />
                        </div>

                    </div>
                </div>
            </DialogContent>
        </Dialog>
    );
};

export default AdvanceSettings;
