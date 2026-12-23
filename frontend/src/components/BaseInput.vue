<template>
  <div class="base-input-wrapper">
    <label v-if="label" class="base-input-label">
      {{ label }}
      <span v-if="required" class="required-asterisk">*</span>
    </label>
    <div class="input-container" :class="{ 'has-error': !!error, 'is-disabled': disabled }">
      <slot name="prepend"></slot>
      <input
        class="base-input"
        :type="type"
        :value="modelValue"
        :placeholder="placeholder"
        :disabled="disabled"
        :required="required"
        :min="min"
        :max="max"
        :step="step"
        @input="$emit('update:modelValue', ($event.target as HTMLInputElement).value)"
        @blur="$emit('blur', $event)"
      />
      <slot name="append"></slot>
    </div>
    <span v-if="error" class="error-message">{{ error }}</span>
  </div>
</template>

<script setup lang="ts">
withDefaults(defineProps<{
  modelValue: string | number | null;
  label?: string;
  type?: string;
  placeholder?: string;
  disabled?: boolean;
  required?: boolean;
  error?: string;
  min?: number | string;
  max?: number | string;
  step?: number | string;
}>(), {
  type: 'text',
  disabled: false,
  required: false,
});

defineEmits<{
  (e: 'update:modelValue', value: string): void;
  (e: 'blur', event: FocusEvent): void;
}>();
</script>

<style scoped>
.base-input-wrapper {
  display: flex;
  flex-direction: column;
  gap: 6px;
  width: 100%;
}
.base-input-label {
  font-size: var(--text-sm);
  font-weight: 500;
  color: var(--color-text);
}
.required-asterisk {
  color: var(--color-danger);
  margin-left: 2px;
}
.input-container {
  display: flex;
  align-items: center;
  background-color: var(--color-bg-muted);
  border: 1px solid var(--color-border);
  border-radius: var(--radius-container);
  transition: border-color var(--transition-fast), box-shadow var(--transition-fast);
  overflow: hidden;
}
.input-container:focus-within {
  border-color: var(--color-accent);
  box-shadow: 0 0 0 2px color-mix(in srgb, var(--color-accent) 20%, transparent);
}
.input-container.has-error {
  border-color: var(--color-danger);
}
.input-container.has-error:focus-within {
  box-shadow: 0 0 0 2px color-mix(in srgb, var(--color-danger) 20%, transparent);
}
.input-container.is-disabled {
  background-color: var(--color-bg-subtle);
  opacity: 0.7;
}
.base-input {
  flex: 1;
  border: none;
  background: transparent;
  padding: 8px 12px;
  font-size: var(--text-md);
  color: var(--color-text);
  outline: none;
  min-width: 0;
}
.base-input:disabled {
  cursor: not-allowed;
}
.error-message {
  font-size: var(--text-xs);
  color: var(--color-danger);
  margin-top: 2px;
}
</style>
