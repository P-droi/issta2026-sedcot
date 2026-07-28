#include <stdio.h>

int main(){
    long long int N;
    scanf("%lld",&N);

    char name[50];
    int i=0;
    while(N!=0){
        N--;
        int k=N%26;
        name[i]='a'+k;
        N/=26;
        i++;
    }

    for(int j=i-1;j>=0;j--){
        printf("%c",name[j]);
    }
    return 0;
}