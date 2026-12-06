import repository from './repository'

const resource = 'backups/runs'

export default {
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
