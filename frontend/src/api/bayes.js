import repository from './repository'

const resource = 'bayes/runs'

const sources = 'bayes/sources'

export default {
  getSources() {
    return repository.get(`/${sources}/`)
  },
  addSource(data) {
    return repository.post(`/${sources}/`, data)
  },
  deleteSource(id) {
    return repository.delete(`/${sources}/${id}/`)
  },
  getSummary() {
    return repository.get(`/${resource}/summary/`)
  },
  getRuns(params) {
    return repository.get(`/${resource}/`, { params })
  },
  getRun(id) {
    return repository.get(`/${resource}/${id}/`)
  },
}
