
import argparse
import json
import sys
from pathlib import Path
import re

from jsonavu.avu2json import RE_UNIT

from idms.common.irods.irods_helper import irodsConnect
from idms.common.irods.irods_structured_metadata import (
    add_json_to_object,
    get_all_metadata_as_json,
    get_all_namespaces,
    remove_json_from_object
)

def get_irods_session(args):
    """Helper to initialize python-irods-client session using CLI arguments."""
    print(f"Connecting to iRODS (Env File: {args.irods_env_file}, Auth File: {args.irods_auth_file})", file=sys.stderr)

    session_params = {
                        'irodsfile': args.irods_env_file,
                        'use_ssl': True,
                        'refresh_time': 3600,
                        'irods_authentication_file': args.irods_auth_file
    }   
    return irodsConnect(**session_params)


def valid_namespace( namespace: str) -> bool:
    pattern = re.compile(RE_UNIT)
    fake_unit = f"{namespace}_0_s"
    unit = pattern.match(fake_unit)

    if not unit:
        print(f"THE NAMESPACE IDENTIFIER '{namespace}' IS NOT VALID!", file=sys.stderr)
        sys.exit(1)
        #return False
    return namespace


def handle_add(args):
    irods_session = get_irods_session(args)
    with open( args.file, "r", encoding="utf-8") as f:
        data = json.load(f)
        add_json_to_object( irods_session, args.irods_path, data, args.namespace, args.schema, args.uri)
    

def handle_get(args):
    irods_session = get_irods_session(args)
    structured_dict, unstructured_list = get_all_metadata_as_json(irods_session, args.irods_path)
    if args.namespace:
        if args.namespace not in structured_dict:
             print(f"The given namespace {args.namespace} is not part of {args.irods_path}!", file=sys.stderr)
             sys.exit(1)
        structured_dict = structured_dict[args.namespace]
        print(f"structured metadata on {args.irods_path} in namespace {args.namespace}:", file=sys.stderr)
    else:
        print(f"unstructured metadata on {args.irods_path}:", file=sys.stderr)    
        pretty_list = json.dumps(unstructured_list, indent=4)
        print(pretty_list)
        print("-------")
        print(f"structured metadata on {args.irods_path}:", file=sys.stderr)

    pretty_json = json.dumps(structured_dict, indent=4)
    print(pretty_json)
    pass


def handle_del(args):
    irods_session = get_irods_session(args)
    remove_json_from_object( irods_session, args.irods_path, args.namespace)
    pass


def handle_namespaces(args):
    irods_session = get_irods_session(args)
    namespaces = get_all_namespaces( irods_session, args.irods_path )
    pretty_json = json.dumps(namespaces, indent=4)

    print(f"namespaces in use on {args.irods_path}:", file=sys.stderr)
    print(pretty_json)

    
def setup_parser() -> argparse.ArgumentParser:
    session_parser = argparse.ArgumentParser(add_help=False)
    session_parser.add_argument( "--irods-env-file",type=Path, default=Path("~/.irods/irods_environment.json").expanduser(), help="Path to custom iRODS environment JSON file" )
    session_parser.add_argument( "--irods-auth-file",type=Path,default=Path("~/.irods/.irodsA").expanduser(), help="Path to custom iRODS authentication file" )

    parser = argparse.ArgumentParser(description="iDMS iRODS utility to get/add structured metadata (json) from irods objects")
    subparsers = parser.add_subparsers(dest="command", required=True, help="Subcommand to execute")

    # Subcommand: add
    parser_add = subparsers.add_parser("add", parents=[session_parser], help="add json-document as AVUs to IRODS [under a namespace]")
    parser_add.add_argument( "irods_path", type=str, help="Target iRODS collection or data object" )
    parser_add.add_argument( "-f", "--file", type=str, help="Filesystem path to the local JSON file containing metadata" )
    parser_add.add_argument( "-n", "--namespace", type=valid_namespace, default=None, help="Optional namespace string, may only contain [a-ZA-Z_]" )
    parser_add.add_argument( "--uri",          type=str, default=None, help="Optional namespace URI" )
    parser_add.add_argument( "-s", "--schema", type=str, default=None, help="Optional path to a JSON schema for validation" )
    
    # Subcommand: get
    parser_get = subparsers.add_parser("get", parents=[session_parser], help="get json-document from IRODS [for a namespace]")
    parser_get.add_argument( "irods_path", type=str, help="Target iRODS collection or data object" )
    parser_get.add_argument( "-n", "--namespace", type=valid_namespace, default=None, help="Optional namespace string, may only contain [a-ZA-Z_]" )

    # Subcommand: remove
    parser_del = subparsers.add_parser("del", parents=[session_parser], help="get json-document from IRODS [for a namespace]")
    parser_del.add_argument( "irods_path", type=str, help="Target iRODS collection or data object" )
    parser_del.add_argument( "-n", "--namespace", type=valid_namespace,  help="Optional namespace string, may only contain [a-ZA-Z_]" )

    # Subcommand: namespaces
    parser_ns = subparsers.add_parser("namespaces", parents=[session_parser], help="get all namespaces from an IRODS object")
    parser_ns.add_argument( "irods_path", type=str, help="Target iRODS collection or data object" )

    return parser


def main():
    parser = setup_parser()
    args = parser.parse_args()
    if args.command == "add":
        handle_add(args)
    elif args.command == "get":
        handle_get(args)
    elif args.command == "del":
        handle_del(args)
    elif args.command == "namespaces":
        handle_namespaces(args)
    else:
        parser.print_help()
        sys.exit(1)


if __name__=="__main__":
    main()

