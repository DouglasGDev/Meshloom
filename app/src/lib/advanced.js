import { createContext, useContext } from 'react'

// Modo avançado: medições, nomes internos e JSON. Desligado, a tela fala a língua de quem modela.
export const Advanced = createContext(false)
export const useAdvanced = () => useContext(Advanced)
