# Use jsonavu to store structured metadata as attribute, value, unit (AVU) metadata in iRODS
# Use different namespaces for separate json structures

import sys
import re

from jsonavu.avu2json import RE_UNIT
from irods.models import CollectionMeta
from irods.meta import iRODSMeta
from idms.common.constants.attribute_names import (
    ATTR_NAMESPACE,
    ATTR_NAMESPACE_URI,
    ATTR_NAMESPACE_SCHEMAPATH,
    ATTR_NAMESPACE_INTENDED_USE
)
from idms.common.model.dataclasses import (
    Namespace,
    AVU
)
from idms.common.irods.iqry import qcollmeta
import jsonavu

def is_namespace_valid(namespace: str) -> bool:
    """
    Check whether a namespace matches the expected naming convention,
    taken from variable RE_UNIT in jsonavu.avu2json
    ```
    Regex pattern: '^[a-zA-Z0-9_]+_([0-9]+)_([osbanze])((?<=o)[0-9]+)?((?:#[0-9]+?)*)'

        ^                       Start of the string
        [a-zA-Z0-9_]+           One or more letters, digits, or underscores
        _                       Literal underscore
        ([0-9]+)                Capture group 1: one or more digits
        _                       Literal underscore
        ([osbanze])             Capture group 2: one of o, s, b, a, n, z, e
        ((?<=o)[0-9]+)?         Capture group 3: optional digits, only after 'o'
        ((?:#[0-9]+?)*)         Capture group 4: zero or more '#'-separated numbers

    Important details:
        1. Positive lookbehind: (?<=o)
           Checks whether the preceding character is 'o', without consuming it.

        2. Last group: ((?:#[0-9]+?)*)
           - (?:...)   Non-capturing group
           - #         Literal hash character
           - [0-9]+?   One or more digits (lazy matching)
           - *         Zero or more repetitions
    ```
    Args:
        namespace: Name of the namespace to validate.

    Returns:
        bool: True if the namespace is valid, otherwise False.
    """
    pattern = re.compile(RE_UNIT)
    root_unit = f"{namespace}_0_s"
    match = pattern.match(root_unit)

    if not match:
        print(f"The namespace identifier '{namespace}' is not valid!", file=sys.stderr)
        sys.exit(1)

    return True


def get_all_namespaces(irods_session, irods_collection_path :str) -> list[Namespace]:
    """
    This function will return a list of all used namespaces for structured metadata, along
    with additional information e.g. path to schemafile, schemata-uri if available.

    returns a list of Namespaces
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

        ns = Namespace(
            identifier=namespace_identifier,
            uri=uri_value or None,
            schemapath=schema_value or None,
            intended_use=intended_use or None,
        )
        result.append(ns)
    return result


def get_namespace(irods_session, irods_collection_path :str, namespace:str) -> list[Namespace]:
    all_namespaces = get_all_namespaces(irods_session, irods_collection_path)
    return next((ns for ns in all_namespaces if ns.identifier == namespace), None)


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
            AVU(record[CollectionMeta.name], record[CollectionMeta.value], record[CollectionMeta.units])
            for record in collection_metadata if record[CollectionMeta.units] and record[CollectionMeta.units].startswith(namespace)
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
        name = namespace.identifier
        jsonavu_metadata_for_ns = [
            AVU( record[CollectionMeta.name], record[CollectionMeta.value],  record[CollectionMeta.units])
            for record in collection_metadata
                 if record[CollectionMeta.units] and record[CollectionMeta.units].startswith(name + "_")
        ]
        data = jsonavu.avu2json(jsonavu_metadata_for_ns, name) #or {}
        structured_metadata[name] = data

    # now add the unstructured metadata
    namespace_names = tuple([f"{ns.identifier}_" for ns in namespaces])

    # unstructured metadata has no unit starting with any of the namespace names
    unstructured_metadata = [ AVU(a = item[CollectionMeta.name],
                                  v = item[CollectionMeta.value],
                                  u = item[CollectionMeta.units])
                              for item in collection_metadata
                              if not (item[CollectionMeta.units] and item[CollectionMeta.units].startswith(namespace_names))
                            ]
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
    matching_namespaces = [n for n in namespaces if n.identifier == namespace]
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
        (n for n in namespaces if n.identifier == namespace),
        None,
    )

    if not matching_namespace:
        return

    collection_metadata = coll.metadata.items()
    for avu in collection_metadata:
        # The trailing underscore is important, otherwise one namespace-prefix could match another namespace
        if avu.units and avu.units.startswith(f"{matching_namespace.identifier}_"):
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


def rename_namespace(irods_session, irods_collection_path :str, old_name: str, new_name: str) -> bool:
    """

    Args:
        irods_session (_type_): _description_
        irods_collection_path (str): _description_
        old_name (str): _description_
        new_name (str): _description_

    Returns:
        bool: _description_
    """
    is_namespace_valid(old_name)
    is_namespace_valid(new_name)

    existing_namespaces = get_all_namespaces(irods_session, irods_collection_path)
    if next((ns for ns in existing_namespaces if ns.identifier == new_name), None):
        print(f"The new namespace identifier {new_name} already exists!", file=sys.stderr)
        sys.exit(1)

    existing_namespace = next((ns for ns in existing_namespaces if ns.identifier == old_name), None)
    if not existing_namespace:
        print(f"The old namespace identifier {old_name} doesn't exist", file=sys.stderr)
        sys.exit(1)

    schemapath = existing_namespace.schemapath
    uri = existing_namespace.uri
    intended_use = existing_namespace.intended_use
    data = get_json_from_collection(irods_session, irods_collection_path, old_name)

    add_json_to_object(irods_session, irods_collection_path, data, new_name, schemapath, uri, intended_use)
    remove_json_from_object(irods_session, irods_collection_path, old_name)
    return True