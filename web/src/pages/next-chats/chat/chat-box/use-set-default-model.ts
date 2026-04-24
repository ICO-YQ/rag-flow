import { LlmModelType } from '@/constants/knowledge';
import { useComposeLlmOptionsByModelTypes } from '@/hooks/use-llm-request';
import { useFetchTenantInfo } from '@/hooks/use-user-setting-request';
import { useEffect } from 'react';
import { UseFormReturn } from 'react-hook-form';

export function useSetDefaultModel(form: UseFormReturn<any>) {
  const modelOptions = useComposeLlmOptionsByModelTypes([
    LlmModelType.Chat,
    LlmModelType.Image2text,
  ]);
  const { data: tenantInfo } = useFetchTenantInfo();

  useEffect(() => {
    if (form.getValues('llm_id')) {
      return;
    }

    const availableModels = modelOptions.flatMap((group) =>
      (group.options || []).map((option) => String(option.value)),
    );
    if (availableModels.length === 0) {
      return;
    }

    const tenantDefaultModel = tenantInfo?.llm_id;
    const nextModel =
      tenantDefaultModel && availableModels.includes(tenantDefaultModel)
        ? tenantDefaultModel
        : availableModels[0];

    if (nextModel) {
      form.setValue('llm_id', nextModel);
    }
  }, [form, modelOptions, tenantInfo?.llm_id]);
}
