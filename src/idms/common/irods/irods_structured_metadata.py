# Use jsonavu to store structured metadata as attribute, value, unit (AVU) metadata in iRODS
# Use different namespaces for separate json structures

import sys
from irods.models import CollectionMeta
from irods.meta import iRODSMeta
from idms.common.constants.attribute_names import (
    ATTR_NAMESPACE,
    ATTR_NAMESPACE_URI,
    ATTR_NAMESPACE_SCHEMAPATH,
    ATTR_NAMESPACE_INTENDED_USE
)
from idms.common.irods.iqry import qcollmeta
import jsonavu

_KEY_NAMESPACE_IDENTIFIER = 'name'
_KEY_NAMESPACE_URI = 'uri'
_KEY_NAMESPACE_SCHEMAPATH = 'schemapath'
_KEY_NAMESPACE_INTENDED_USE = 'intended_use'

def get_all_namespaces(irods_session, irods_collection_path :str) -> list[dict]:
    """
    This function will return a list of all used namespaces for structured metadata, along
    with additional information e.g. path to schemafile, schemata-uri if available.

    returns a list of objects containing "namespace", "schemapath", "uri", "intended_use"

    e.g.:
    {
       namespace:    "default-meta",
       uri:          "organisation_name.nl/namespaces/catalog",
       schemapath:   "/zone/system/schemata/organisation_name/default.json"
       intended_use: "PROJECT"
    },
    {  namespace:    "free-metadata",
       uri:          None,
       schemapath:   None,
       intended_use: None
    }
    """
    result = []

    coll = irods_session.collections.get(irods_collection_path)
    collection_metadata = qcollmeta(irods_session, coll.path)
    namespaces = [x[CollectionMeta.value] for x in collection_metadata if x[CollectionMeta.name] == ATTR_NAMESPACE]

    # example: ['user::namespace::project_data', 'user::namespace::collection_defaults']
    for namespace_identifier in namespaces:
        uri_value = next((x[CollectionMeta.value] for x in collection_metadata if x[CollectionMeta.name] == ATTR_NAMESPACE_URI + namespace_identifier), None)
        schema_value = next((x[CollectionMeta.value] for x in collection_metadata if x[CollectionMeta.name] == ATTR_NAMESPACE_SCHEMAPATH + namespace_identifier), None)
        intended_use = next((x[CollectionMeta.value] for x in collection_metadata if x[CollectionMeta.name] == ATTR_NAMESPACE_INTENDED_USE + namespace_identifier), None)

        ns = {_KEY_NAMESPACE_IDENTIFIER: namespace_identifier}
        if uri_value:
           ns[_KEY_NAMESPACE_URI] = uri_value
        if schema_value:
           ns[_KEY_NAMESPACE_SCHEMAPATH] = schema_value
        if intended_use:
           ns[_KEY_NAMESPACE_INTENDED_USE] = intended_use
        result.append(ns)
    return result


def get_json_from_collection(irods_session, collection_path :str, namespace :str) -> dict:
    """ This function returns a json of structured metadata from a collection, with a given namespace

    Args:
        irods_session: The active iRODS session
        irods_collection_path (str): the iRODS path of the collection
        namespace (str): the namespace to look for in the structured metadata

    Returns:
        dict: json structured metadata
    """
    collection_metadata = qcollmeta(irods_session, collection_path)

    jsonavu_metadata_for_ns = [
            {
                'a': record[CollectionMeta.name],
                'v': record[CollectionMeta.value],
                'u': record[CollectionMeta.units]
            } for record in collection_metadata if record[CollectionMeta.units] and record[CollectionMeta.units].startswith(namespace)
    ]
    data = jsonavu.avu2json(jsonavu_metadata_for_ns, namespace) or None
    return data


def get_all_metadata_as_json(irods_session, collection_path: str) -> tuple[dict, list]:
    """Returns a tuple of a dict with all namespaced AVUs, and a list containing all namespace-less AVUs:
       {
          'metadata':
                x:  123,
                y:  6435,
           'namespace1': {},
           'namespace2': {}
       }

    Args:
        irods_session: the active iRODS session
        collection_path (str): the iRODS path of the collection

    Returns:
        tuple: structured_metadata, unstructured_metadata
    """
    structured_metadata = {}
    collection_metadata = qcollmeta(irods_session, collection_path)
    namespaces = get_all_namespaces(irods_session, collection_path)

    for namespace in namespaces:
        name = namespace['name']
        jsonavu_metadata_for_ns = [
            {
                'a': record[CollectionMeta.name],
                'v': record[CollectionMeta.value],
                'u': record[CollectionMeta.units]
            } for record in collection_metadata
                 if record[CollectionMeta.units] and record[CollectionMeta.units].startswith(name + "_")
        ]
        data = jsonavu.avu2json(jsonavu_metadata_for_ns, name) #or {}
        structured_metadata[name] = data

    # now add the unstructured metadata
    namespace_names = tuple([x['name'] for x in namespaces])

    # unstructured metadata has no unit starting with any of the namespace names
    unstructured_metadata = [{'a': item[CollectionMeta.name], 'v': item[CollectionMeta.value], 'u': item[CollectionMeta.units]} for item in collection_metadata
                                 if not (item[CollectionMeta.units] and item[CollectionMeta.units].startswith(namespace_names))]
    return structured_metadata, unstructured_metadata


def add_json_to_object(
    irods_session,
    object_path: str,
    data: dict,
    namespace: str,
    schemapath: str = None,
    uri: str = None,
    intended_use: str = None,
) -> None:
    """Adds a json structured metadata with a given namespace to an iRODS object.
        If the namespace exists already, the old namespace related metadata is removed first.

    Args:
        irods_session: the active iRODS session
        object_path (str): the iRODS path of the collection
        data (dict): a json of the structured metadata for the namespace
        namespace (str): the name of the namespace
        schemapath (str, optional): path to the used schema. Defaults to None.
        uri (str, optional): the uri of the namespace. Defaults to None.
        intended_use (str, optional): intended us of the metadata. Defaults to None.
    """
    coll = irods_session.collections.get(object_path)

    # TODO Make this work for data objects

    namespaces = get_all_namespaces(irods_session, object_path)
    matching_namespaces = [n for n in namespaces if n[_KEY_NAMESPACE_IDENTIFIER] == namespace]
    if matching_namespaces:
        print(f"The namespace {namespace} is already in use, will remove data first!", file=sys.stderr)
        remove_json_from_object(irods_session, object_path, namespace)

    # return if empty data is saved, also not save the namespace information.
    if not data:
        return

    avu_list = jsonavu.json2avu(data, namespace)

    for avu in avu_list :
        new_avu = iRODSMeta(avu['a'], avu['v'], avu['u'])
        coll.metadata.add(new_avu)

    coll.metadata.add(iRODSMeta(ATTR_NAMESPACE, namespace, None))
    if schemapath:
        coll.metadata.add(iRODSMeta(ATTR_NAMESPACE_SCHEMAPATH + namespace, schemapath, None))
    if uri:
        coll.metadata.add(iRODSMeta(ATTR_NAMESPACE_URI + namespace, uri, None))
    if intended_use:
        coll.metadata.add(iRODSMeta(ATTR_NAMESPACE_INTENDED_USE + namespace, intended_use, None))
    return


def remove_json_from_object(irods_session, collection_path :str, namespace :str):
    """ Removes a json structured metadata with a given namespace from an iRODS object.

    Args:
        irods_session: the active iRODS session
        object_path (str): the iRODS path of the collection
        namespace (str): the name of the namespace
                
    """
    coll = irods_session.collections.get(collection_path)
    # TODO Make this work for data objects

    namespaces = get_all_namespaces(irods_session, collection_path)
    matching_namespace = next(
        (n for n in namespaces if n[_KEY_NAMESPACE_IDENTIFIER] == namespace),
        None,
    )

    if not matching_namespace:
        return

    collection_metadata = coll.metadata.items()
    for avu in collection_metadata:
        # The trailing underscore is important, otherwise one namespace-prefix could match another namespace
        if avu.units and avu.units.startswith(f"{matching_namespace[_KEY_NAMESPACE_IDENTIFIER]}_"):
            coll.metadata.remove(avu)

    # Finally remove the namespace itself and its additional attributes
    additional_attributes = [
        f"{ATTR_NAMESPACE_SCHEMAPATH}{namespace}",
        f"{ATTR_NAMESPACE_URI}{namespace}",
        f"{ATTR_NAMESPACE_INTENDED_USE}{namespace}",
    ]

    for m in collection_metadata:
        if m.name in additional_attributes:
            coll.metadata.remove(m)

        if m.name == ATTR_NAMESPACE and m.value == namespace:
            coll.metadata.remove(m)
    return
