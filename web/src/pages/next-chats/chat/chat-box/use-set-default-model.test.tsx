import { renderHook } from '@testing-library/react';
import { useSetDefaultModel } from './use-set-default-model';

const mockUseComposeLlmOptionsByModelTypes = jest.fn();
const mockUseFetchTenantInfo = jest.fn();

jest.mock('@/hooks/use-llm-request', () => ({
  useComposeLlmOptionsByModelTypes: (...args: unknown[]) =>
    mockUseComposeLlmOptionsByModelTypes(...args),
}));

jest.mock('@/hooks/use-user-setting-request', () => ({
  useFetchTenantInfo: () => mockUseFetchTenantInfo(),
}));

describe('useSetDefaultModel', () => {
  beforeEach(() => {
    jest.clearAllMocks();
  });

  it('prefers the tenant default model when it is available', () => {
    mockUseComposeLlmOptionsByModelTypes.mockReturnValue([
      {
        label: 'Tongyi-Qianwen',
        options: [
          { value: 'glm-5.1@Tongyi-Qianwen' },
          { value: 'qwen3.5-122b-a10b@Tongyi-Qianwen' },
        ],
      },
    ]);
    mockUseFetchTenantInfo.mockReturnValue({
      data: { llm_id: 'qwen3.5-122b-a10b@Tongyi-Qianwen' },
    });

    const form = {
      getValues: jest.fn().mockReturnValue(''),
      setValue: jest.fn(),
    } as any;

    renderHook(() => useSetDefaultModel(form));

    expect(form.setValue).toHaveBeenCalledWith(
      'llm_id',
      'qwen3.5-122b-a10b@Tongyi-Qianwen',
    );
  });

  it('falls back to the first available model when the tenant default is unavailable', () => {
    mockUseComposeLlmOptionsByModelTypes.mockReturnValue([
      {
        label: 'Tongyi-Qianwen',
        options: [{ value: 'qwen3.5-122b-a10b@Tongyi-Qianwen' }],
      },
    ]);
    mockUseFetchTenantInfo.mockReturnValue({
      data: { llm_id: 'glm-5.1@Tongyi-Qianwen' },
    });

    const form = {
      getValues: jest.fn().mockReturnValue(''),
      setValue: jest.fn(),
    } as any;

    renderHook(() => useSetDefaultModel(form));

    expect(form.setValue).toHaveBeenCalledWith(
      'llm_id',
      'qwen3.5-122b-a10b@Tongyi-Qianwen',
    );
  });

  it('does not override an existing selection', () => {
    mockUseComposeLlmOptionsByModelTypes.mockReturnValue([
      {
        label: 'Tongyi-Qianwen',
        options: [{ value: 'qwen3.5-122b-a10b@Tongyi-Qianwen' }],
      },
    ]);
    mockUseFetchTenantInfo.mockReturnValue({
      data: { llm_id: 'qwen3.5-122b-a10b@Tongyi-Qianwen' },
    });

    const form = {
      getValues: jest.fn().mockReturnValue('already-selected@ZHIPU-AI'),
      setValue: jest.fn(),
    } as any;

    renderHook(() => useSetDefaultModel(form));

    expect(form.setValue).not.toHaveBeenCalled();
  });
});
